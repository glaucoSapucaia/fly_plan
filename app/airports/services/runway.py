from __future__ import annotations

"""RunwayChecker: verifica se uma pista é operável para uma aeronave.

Fase 1 (MVP):
  - Comprimento: LDA × fator >= comprimento requerido pela aeronave
    Fator 1,25 (pista seca/asfalto) | 1,43 (molhada ou grama)
  - PCN × ACN: PCN >= ACN da aeronave (apenas MTOW > 5700 kg)
  - Largura mínima: width_m >= mínimo da categoria (A:18 / B:23 / C:30 / D:45 m)

Distância de pouso: d = Vref² / (2g × 0,15) em metros. Fator de desaceleração
0,15g é conservador (sem reversores, planejamento pré-voo em ISA/nível do mar).
"""

from typing import Literal

from airports.models.airport import Runway
from airports.models.runway_check import CheckStatus, RunwayCheckResult, RunwayItemResult
from dispatch.models.aircraft import Aircraft

# Largura mínima de pista por categoria de mínimos ICAO (metros)
_MIN_WIDTH_M: dict[str, float] = {
    "A": 18.0,
    "B": 23.0,
    "C": 30.0,
    "D": 45.0,
}

# Acima desse MTOW a checagem PCN/ACN é obrigatória (ICAO Annex 14)
_PCN_REQUIRED_MTOW_KG = 5700.0

# Margem abaixo da qual o status muda de OK para CAUTION (10%)
_CAUTION_MARGIN = 0.10


def _status(actual: float, required: float) -> tuple[CheckStatus, float]:
    """Retorna (status, margem_pct) dados valores real e requerido."""
    if actual < required:
        return CheckStatus.IMPERATIVE, (actual - required) / required
    margin = (actual - required) / required
    if margin < _CAUTION_MARGIN:
        return CheckStatus.CAUTION, margin
    return CheckStatus.OK, margin


class RunwayChecker:
    """Realiza a checagem de pista para uma aeronave em uma condição específica."""

    def __init__(
        self,
        aircraft: Aircraft,
        landing_weight_kg: float | None = None,
    ) -> None:
        self.aircraft = aircraft
        # Peso de pouso: se não informado, usa MTOW como conservador
        self.landing_weight_kg = landing_weight_kg or aircraft.weights.mtow_kg

    def check(
        self,
        airport_icao: str,
        runway: Runway,
        condition: Literal["dry", "wet", "grass"] = "dry",
    ) -> RunwayCheckResult:
        items: list[RunwayItemResult] = []

        # -- 1. Comprimento --------------------------------------------------
        factor = 1.25 if condition == "dry" else 1.43
        # Comprimento de pouso requerido: estimamos a partir do Vref.
        # Fórmula simplificada: distância de pouso ≈ Vref² / (2g × 0,4) em m
        # Para o MVP usamos um valor de referência por categoria se Vref não estiver disponível.
        required_landing_m = self._required_landing_m()
        # LDA deve ser >= requerido × fator (o fator já está "embutido" na pista)
        # Convenção: LDA / fator >= required. Equivalente: LDA >= required * fator.
        effective_lda = runway.lda_m / factor
        status, margin = _status(effective_lda, required_landing_m)
        items.append(RunwayItemResult(
            item="length",
            status=status,
            actual=round(effective_lda, 1),
            required=round(required_landing_m, 1),
            margin_pct=round(margin * 100, 1),
            note=f"LDA {runway.lda_m:.0f} m / fator {factor} = {effective_lda:.0f} m efetivos",
        ))

        # -- 2. PCN × ACN ----------------------------------------------------
        if self.aircraft.weights.mtow_kg > _PCN_REQUIRED_MTOW_KG:
            if self.aircraft.acn is None:
                items.append(RunwayItemResult(
                    item="pcn",
                    status=CheckStatus.SKIPPED,
                    note="ACN não cadastrado — verifique o AFM e atualize o cadastro",
                ))
            elif runway.pcn is None:
                items.append(RunwayItemResult(
                    item="pcn",
                    status=CheckStatus.SKIPPED,
                    note="PCN não publicado para esta pista — consulte ROTAER/AISWEB",
                ))
            else:
                status, margin = _status(float(runway.pcn), self.aircraft.acn)
                items.append(RunwayItemResult(
                    item="pcn",
                    status=status,
                    actual=float(runway.pcn),
                    required=self.aircraft.acn,
                    margin_pct=round(margin * 100, 1),
                    note=f"PCN {runway.pcn} × ACN {self.aircraft.acn}",
                ))
        else:
            items.append(RunwayItemResult(
                item="pcn",
                status=CheckStatus.SKIPPED,
                note=f"MTOW {self.aircraft.weights.mtow_kg:.0f} kg ≤ 5700 kg — verificação PCN não obrigatória",
            ))

        # -- 3. Largura mínima -----------------------------------------------
        min_width = _MIN_WIDTH_M.get(self.aircraft.category, 18.0)
        status, margin = _status(runway.width_m, min_width)
        items.append(RunwayItemResult(
            item="width",
            status=status,
            actual=runway.width_m,
            required=min_width,
            margin_pct=round(margin * 100, 1),
            note=f"largura {runway.width_m:.0f} m, mínimo cat. {self.aircraft.category}: {min_width:.0f} m",
        ))

        return RunwayCheckResult(
            airport_icao=airport_icao,
            runway_designator=runway.designator,
            aircraft_registration=self.aircraft.registration,
            condition=condition,
            items=items,
        )

    def _required_landing_m(self) -> float:
        """Distância de pouso mínima requerida pela aeronave (metros).

        Para o MVP usa Vref quando disponível, ou uma tabela conservadora por categoria.
        Fórmula simplificada (método energy): d = Vref_m_s² / (2 × g × decel)
        Decel assumida de 0,15g — conservador, sem reversores; adequado para
        planejamento pré-voo em nível do mar e ISA padrão.
        """
        g = 9.81  # m/s²
        decel_g = 0.15  # conservador: sem reversores, planejamento pré-voo (≈ 0,15g)

        if self.aircraft.vref_kt is not None:
            vref_ms = self.aircraft.vref_kt * 0.5144  # kt → m/s
            dist = (vref_ms ** 2) / (2 * g * decel_g)
            return round(dist, 0)

        # Fallback por categoria (conservador)
        fallback: dict[str, float] = {
            "A": 450.0,
            "B": 600.0,
            "C": 900.0,
            "D": 1200.0,
        }
        return fallback.get(self.aircraft.category, 600.0)
