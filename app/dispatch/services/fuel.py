from __future__ import annotations

from dataclasses import dataclass

from dispatch.models.aircraft import Aircraft
from dispatch.models.flight import Flight
from dispatch.services.airports import airport_position
from dispatch.services.geometry import great_circle_nm


@dataclass(frozen=True)
class LegFuel:
    """Bloqueio de combustivel de um trecho, quebrado por fase."""

    distance_nm: float
    time_min: float
    taxi_l: float
    climb_l: float
    cruise_l: float
    descent_l: float

    @property
    def airborne_l(self) -> float:
        return self.climb_l + self.cruise_l + self.descent_l

    @property
    def total_l(self) -> float:
        return self.taxi_l + self.airborne_l


@dataclass(frozen=True)
class FuelPlan:
    """Resultado do planejamento de combustivel do voo."""

    main_leg: LegFuel
    alternate_leg: LegFuel | None
    reserve_minutes: int
    reserve_l: float
    contingency_l: float

    @property
    def minimum_l(self) -> float:
        total = (
            self.main_leg.total_l
            + self.reserve_l
            + self.contingency_l
        )
        if self.alternate_leg is not None:
            total += self.alternate_leg.airborne_l
        return total

    @property
    def eet_min(self) -> float:
        return self.main_leg.time_min


class FuelPlanner:
    """Calculo do combustivel minimo RBAC 91.

    VFR diurno: destino + 30 min.
    VFR noturno: destino + 45 min.
    IFR: destino + alternativa + 45 min.
    Contingencia: 10% do trecho principal (taxi incluso ate descida).
    """

    RESERVE_MINUTES = {("vfr", "day"): 30, ("vfr", "night"): 45, ("ifr", "day"): 45, ("ifr", "night"): 45}

    def __init__(self, aircraft: Aircraft, flight: Flight, extra_fuel_l: float = 0.0):
        self.aircraft = aircraft
        self.flight = flight
        self.extra_fuel_l = extra_fuel_l

    # -- trechos ---------------------------------------------------------

    def _leg(self, from_icao: str, to_icao: str, *, taxi: bool) -> LegFuel:
        origin = airport_position(from_icao)
        destination = airport_position(to_icao)
        distance = great_circle_nm(origin.lat, origin.lon, destination.lat, destination.lon)

        fuel = self.aircraft.fuel
        cruise_distance = max(
            distance - fuel.climb_distance_nm - fuel.descent_distance_nm,
            0.0,
        )
        cruise_time_h = cruise_distance / fuel.cruise_tas_kt

        taxi_l = fuel.taxi_lph * (fuel.taxi_time_min / 60) if taxi else 0.0
        climb_l = fuel.climb_lph * (fuel.climb_time_min / 60)
        cruise_l = fuel.cruise_lph * cruise_time_h
        descent_l = fuel.descent_lph * (fuel.descent_time_min / 60)

        time_min = (
            (fuel.taxi_time_min if taxi else 0.0)
            + fuel.climb_time_min
            + cruise_time_h * 60
            + fuel.descent_time_min
        )
        return LegFuel(
            distance_nm=distance,
            time_min=time_min,
            taxi_l=taxi_l,
            climb_l=climb_l,
            cruise_l=cruise_l,
            descent_l=descent_l,
        )

    # -- plano ------------------------------------------------------------

    def plan(self) -> FuelPlan:
        main = self._leg(self.flight.origin, self.flight.destination, taxi=True)

        alternate = None
        if self.flight.rules == "ifr" or self.flight.alternate is not None:
            if self.flight.alternate is None:
                raise ValueError(
                    "voo IFR exige aerodromo de alternativa; "
                    "sugestao automatica chega no Modulo 2"
                )
            # Trecho destino -> alternativa com decolagem ja paga pelo trecho
            # principal: sem taxi, nova subida + cruzeiro + descida.
            alternate = self._leg(
                self.flight.destination, self.flight.alternate, taxi=False
            )

        reserve_minutes = self.RESERVE_MINUTES[
            (self.flight.rules, self.flight.period)
        ]
        reserve_l = self.aircraft.fuel.holding_lph * (reserve_minutes / 60)
        # RBAC 91: contingência de 10% só se aplica à aviação comercial (RBAC 121/135).
        # Aviação geral VFR operando sob RBAC 91 não exige contingência.
        contingency_l = 0.10 * main.total_l if self.flight.rules == "ifr" else 0.0

        return FuelPlan(
            main_leg=main,
            alternate_leg=alternate,
            reserve_minutes=reserve_minutes,
            reserve_l=reserve_l,
            contingency_l=contingency_l,
        )

    # -- derivados --------------------------------------------------------

    def block_l(self, plan: FuelPlan) -> float:
        return plan.minimum_l + self.extra_fuel_l

    def endurance_min(self, plan: FuelPlan) -> float:
        airborne_l = self.block_l(plan) - plan.main_leg.taxi_l
        return airborne_l / self.aircraft.fuel.cruise_lph * 60
