"""BalancePlanner: estações, CG por fase, envelope e sugestões de correção."""
from __future__ import annotations

from dataclasses import dataclass

from dispatch.models.aircraft import Aircraft
from dispatch.models.flight import Flight
from dispatch.services.units import liters_to_kg
from dispatch.services.weights import WeightSummary, compute_weights
from wb.models.balance import (
    BalanceResult,
    BalanceStatus,
    CgPoint,
    LoadStation,
    PhaseCg,
)
from wb.services.envelope import cg_limits_at, point_in_polygon

_PHASE_ZFW_STATIONS_TAIL = "combustível"


# ---------------------------------------------------------------------------
# Montagem das estações
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _Seating:
    """Distribuição de passageiros entre as estações dianteira/traseira."""

    fwd_kg: list[float]
    aft_kg: list[float]


def _distribute_pax(arms: dict, pax_kg: list[float], fwd_seats_after_pilot: int) -> _Seating | None:
    """Regra determinística: piloto + primeiros pax dianteiros, resto atrás."""
    if "pax" in arms:
        # Braço médio único: todos os pax na mesma estação.
        return _Seating(fwd_kg=list(pax_kg), aft_kg=[]) if arms.get("pax_aft") is None else None

    if "pax_fwd" not in arms and "pax_aft" not in arms:
        return None

    fwd: list[float] = []
    aft: list[float] = []
    for weight in pax_kg:
        if len(fwd) < max(fwd_seats_after_pilot, 0) or "pax_aft" not in arms:
            fwd.append(weight)
        else:
            aft.append(weight)
    return _Seating(fwd_kg=fwd, aft_kg=aft)


class BalancePlanner:
    """Calcula CG das fases ZFW/TOW/LW e verifica o envelope cadastrado."""

    # ------------------------------------------------------------------
    # API pública

    def plan(
        self,
        aircraft: Aircraft,
        flight: Flight,
        block_fuel_l: float,
        burn_to_destination_l: float,
        weight_summary: WeightSummary | None = None,
    ) -> BalanceResult:
        """Executa o cheque completo; `weight_summary` evita recomputar pesos."""
        summary = weight_summary or compute_weights(
            aircraft, flight, block_fuel_l, burn_to_destination_l
        )
        result = self._plan_core(aircraft, flight, block_fuel_l, burn_to_destination_l, summary)

        if result.status == BalanceStatus.OK and summary.ok:
            return result

        # Um dos lados do cheque falhou: gerar sugestões na ordem do PRD.
        result.suggestions = self._suggest(aircraft, flight, block_fuel_l, burn_to_destination_l)
        return result

    # ------------------------------------------------------------------
    # Núcleo do cálculo

    def _plan_core(
        self,
        aircraft: Aircraft,
        flight: Flight,
        block_fuel_l: float,
        burn_to_destination_l: float,
        summary: WeightSummary,
        fwd_seats_after_pilot: int | None = None,
    ) -> BalanceResult:
        arms = aircraft.arms
        envelope = [CgPoint.model_validate(v) for v in aircraft.cg_envelope]

        reasons: list[str] = []
        warnings: list[str] = []

        if not arms or not envelope:
            warnings.append(
                "cadastro sem braços/envelope de balanceamento — cheque de CG não avaliado"
            )
            for check in summary.checks:
                if check.exceeded:
                    reasons.append(f"{check.label} excedido em {abs(check.margin_kg):.1f} kg")
            return BalanceResult(
                status=BalanceStatus.NO_ENVELOPE,
                zfw_kg=summary.zfw_kg,
                tow_kg=summary.tow_kg,
                lw_kg=summary.lw_kg,
                reasons=reasons,
                warnings=warnings,
            )

        missing = [key for key in ("empty", "pilot") if key not in arms]
        if block_fuel_l > 0 and "fuel" not in arms:
            missing.append("fuel")
        if flight.pax_kg:
            if "pax" not in arms and "pax_fwd" not in arms and "pax_aft" not in arms:
                missing.append("pax")
        if flight.baggage_kg > 0:
            if "baggage_aft" not in arms and "baggage_fwd" not in arms:
                missing.append("baggage")
        if missing:
            station_pt = {
                "empty": "peso vazio",
                "pilot": "piloto",
                "fuel": "combustível",
                "pax": "pax",
                "baggage": "bagagem",
            }
            described = ", ".join(station_pt.get(k, k) for k in missing)
            warnings.append(
                "braço ausente para estação: " + described
                + " — cheque de CG não avaliado; complete o cadastro"
            )
            return BalanceResult(
                status=BalanceStatus.NO_ENVELOPE,
                zfw_kg=summary.zfw_kg,
                tow_kg=summary.tow_kg,
                lw_kg=summary.lw_kg,
                reasons=reasons,
                warnings=warnings,
            )

        stations: list[LoadStation] = []
        stations.append(LoadStation(label="Aeronave vazia", weight_kg=aircraft.weights.empty_kg, arm_in=arms["empty"]))
        stations.append(LoadStation(label="Piloto", weight_kg=flight.pilot_kg, arm_in=arms["pilot"]))

        seats = int(arms.get("pax_fwd_seats", 2)) - 1 if fwd_seats_after_pilot is None else fwd_seats_after_pilot
        seating = _distribute_pax(arms, flight.pax_kg, seats)
        if seating is None:
            warnings.append("configuração de braços de pax inconsistente — cheque de CG não avaliado")
            return BalanceResult(
                status=BalanceStatus.NO_ENVELOPE,
                zfw_kg=summary.zfw_kg,
                tow_kg=summary.tow_kg,
                lw_kg=summary.lw_kg,
                reasons=reasons,
                warnings=warnings,
            )

        if seating.fwd_kg:
            arm = arms.get("pax_fwd", arms.get("pax"))
            stations.append(LoadStation(label=f"Pax dianteiros ({len(seating.fwd_kg)})", weight_kg=sum(seating.fwd_kg), arm_in=arm))
        if seating.aft_kg:
            stations.append(LoadStation(label=f"Pax traseiros ({len(seating.aft_kg)})", weight_kg=sum(seating.aft_kg), arm_in=arms["pax_aft"]))

        if flight.baggage_kg > 0:
            baggage_arm = arms.get("baggage_aft", arms.get("baggage_fwd"))
            stations.append(LoadStation(label="Bagagem", weight_kg=flight.baggage_kg, arm_in=baggage_arm))

        density = aircraft.fuel.fuel_density_kg_per_l
        fuel_kg = liters_to_kg(block_fuel_l, density)
        burn_kg = liters_to_kg(burn_to_destination_l, density)
        fuel_arm = arms["fuel"]

        moment_zfw = sum(s.moment_kg_in for s in stations)
        stations.append(LoadStation(label="Combustível (decolagem)", weight_kg=fuel_kg, arm_in=fuel_arm))

        moments = {
            "ZFW": moment_zfw,
            "TOW": moment_zfw + fuel_kg * fuel_arm,
            "LW": moment_zfw + (fuel_kg - burn_kg) * fuel_arm,
        }
        weights = {"ZFW": summary.zfw_kg, "TOW": summary.tow_kg, "LW": summary.lw_kg}

        vertices = [(p.cg_in, p.weight_kg) for p in envelope]
        phases: list[PhaseCg] = []
        status = BalanceStatus.OK
        _TOL_IN = 0.05  # tolerância de borda (in) para soma de momentos em float
        for phase_name in ("ZFW", "TOW", "LW"):
            weight = weights[phase_name]
            cg = moments[phase_name] / weight
            fwd_limit, aft_limit = cg_limits_at(weight, envelope)
            inside = point_in_polygon(cg, weight, vertices)
            if not inside and fwd_limit is not None and aft_limit is not None:
                # Borda exata (ray casting par-ímpar não garante borda) conta como dentro.
                inside = abs(cg - fwd_limit) <= _TOL_IN or abs(cg - aft_limit) <= _TOL_IN
            message = ""
            if not inside:
                if fwd_limit is None or aft_limit is None:
                    message = f"peso {weight:.0f} kg fora da faixa de peso do envelope"
                    if status == BalanceStatus.OK:
                        status = BalanceStatus.OUT_FWD
                elif cg < fwd_limit - _TOL_IN:
                    message = (
                        f"CG {cg:.1f} in < limite dianteiro {fwd_limit:.1f} in "
                        f"a {weight:.0f} kg (fase {phase_name})"
                    )
                    if status == BalanceStatus.OK:
                        status = BalanceStatus.OUT_FWD
                else:
                    message = (
                        f"CG {cg:.1f} in > limite traseiro {aft_limit:.1f} in "
                        f"a {weight:.0f} kg (fase {phase_name})"
                    )
                    if status == BalanceStatus.OK:
                        status = BalanceStatus.OUT_AFT
            phases.append(
                PhaseCg(
                    phase=phase_name,  # type: ignore[arg-type]
                    weight_kg=round(weight, 1),
                    cg_in=round(cg, 2),
                    fwd_limit_in=round(fwd_limit, 2) if fwd_limit is not None else None,
                    aft_limit_in=round(aft_limit, 2) if aft_limit is not None else None,
                    inside=inside,
                    message=message,
                )
            )
            if message:
                reasons.append(message)

        for check in summary.checks:
            if check.exceeded:
                reasons.append(f"{check.label} excedido em {abs(check.margin_kg):.1f} kg")

        return BalanceResult(
            status=status,
            stations=stations,
            phases=phases,
            zfw_kg=summary.zfw_kg,
            tow_kg=summary.tow_kg,
            lw_kg=summary.lw_kg,
            reasons=reasons,
            warnings=warnings,
        )

    # ------------------------------------------------------------------
    # Sugestões na ordem do PRD: EXTRA > bagagem > remanejar pax > reduzir pax

    def _suggest(
        self, aircraft: Aircraft, flight: Flight, block_fuel_l: float, burn_l: float
    ) -> list[str]:
        suggestions: list[str] = []

        def resolved(flight_variant: Flight, block: float, seats: int | None = None) -> bool:
            summary = compute_weights(aircraft, flight_variant, block, burn_l)
            if not summary.ok:
                return False
            result = self._plan_core(aircraft, flight_variant, block, burn_l, summary, fwd_seats_after_pilot=seats)
            return result.status == BalanceStatus.OK

        # 1. Tirar todo o EXTRA
        if flight.extra_fuel_l > 0:
            block_no_extra = block_fuel_l - flight.extra_fuel_l
            if block_no_extra >= 0 and resolved(flight, block_no_extra):
                suggestions.append(
                    f"retirar todo o EXTRA ({flight.extra_fuel_l:.0f} L) resolve limites e envelope"
                )

        # 2. Reduzir bagagem em blocos de 10 kg
        if flight.baggage_kg > 0:
            steps = 0
            baggage = flight.baggage_kg
            while baggage > 0:
                baggage = max(0.0, baggage - 10)
                steps += 1
                variant = flight.model_copy(update={"baggage_kg": baggage})
                if resolved(variant, block_fuel_l):
                    suggestions.append(
                        f"reduzir bagagem em {steps * 10:.0f} kg resolve limites e envelope"
                    )
                    break

        # 3. Remanejar pax entre estações dianteira/traseira
        base_seats = int(aircraft.arms.get("pax_fwd_seats", 2)) - 1
        if "pax_fwd" in aircraft.arms and "pax_aft" in aircraft.arms and flight.pax_count > 1:
            for delta in (-1, 1):
                seats = base_seats + delta
                if seats < 0 or seats > flight.pax_count:
                    continue
                if resolved(flight, block_fuel_l, seats=seats):
                    direction = "dianteira para traseira" if delta < 0 else "traseira para dianteira"
                    suggestions.append(f"remanejar 1 pax ({direction}) resolve o envelope")
                    break

        # 4. Reduzir pax do último para o primeiro
        if flight.pax_count > 0:
            removed = 0
            removed_kg = 0.0
            pax = list(flight.pax_kg)
            while pax:
                removed_kg += pax.pop()
                removed += 1
                variant = flight.model_copy(update={"pax_kg": pax})
                if resolved(variant, block_fuel_l):
                    suggestions.append(
                        f"reduzir {removed} pax (−{removed_kg:.0f} kg) resolve limites e envelope"
                    )
                    break

        return suggestions
