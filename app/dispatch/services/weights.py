from __future__ import annotations

from dataclasses import dataclass

from dispatch.models.aircraft import Aircraft
from dispatch.models.flight import Flight
from dispatch.services.units import liters_to_kg


@dataclass(frozen=True)
class LimitCheck:
    label: str
    limit_kg: float
    actual_kg: float

    @property
    def margin_kg(self) -> float:
        return round(self.limit_kg - self.actual_kg, 1)

    @property
    def exceeded(self) -> bool:
        return self.actual_kg > self.limit_kg


@dataclass(frozen=True)
class WeightSummary:
    zfw_kg: float
    tow_kg: float
    lw_kg: float
    checks: tuple[LimitCheck, ...]

    @property
    def ok(self) -> bool:
        return not any(check.exceeded for check in self.checks)


def compute_weights(
    aircraft: Aircraft, flight: Flight, block_fuel_l: float, burn_to_destination_l: float
) -> WeightSummary:
    """Pesos previstos do voo a partir do combustivel calculado.

    ZFW = vazio + piloto + pax + bagagem
    TOW = ZFW + combustivel total a decolar
    LW  = TOW - combustivel queimado ate o destino
    """
    weights = aircraft.weights
    density = aircraft.fuel.fuel_density_kg_per_l

    zfw = weights.empty_kg + flight.pilot_kg + flight.pax_total_kg + flight.baggage_kg
    tow = zfw + liters_to_kg(block_fuel_l, density)
    lw = tow - liters_to_kg(burn_to_destination_l, density)

    checks = (
        LimitCheck("MTOW", weights.mtow_kg, tow),
        LimitCheck("MLW", weights.mlw_kg, lw),
        LimitCheck("MZFW", weights.mzfw_kg, zfw),
    )
    return WeightSummary(
        zfw_kg=round(zfw, 1),
        tow_kg=round(tow, 1),
        lw_kg=round(lw, 1),
        checks=checks,
    )
