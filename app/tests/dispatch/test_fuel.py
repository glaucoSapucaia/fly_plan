import pytest

from tests.dispatch.test_models import make_aircraft, make_flight

from dispatch.services.airports import UnknownAirport, airport_position
from dispatch.services.fuel import FuelPlanner
from dispatch.services.units import hhmm, liters_to_kg


@pytest.fixture(scope="module")
def aircraft():
    return make_aircraft()


def test_unknown_airport_raises(aircraft) -> None:
    flight = make_flight(destination="ZZZZ")
    with pytest.raises(UnknownAirport):
        FuelPlanner(aircraft, flight).plan()


def test_vfr_day_is_leg_plus_30min(aircraft) -> None:
    plan = FuelPlanner(aircraft, make_flight()).plan()
    main = plan.main_leg

    assert plan.reserve_minutes == 30
    assert plan.reserve_l == pytest.approx(aircraft.fuel.cruise_lph * 0.5)
    # VFR não exige contingência (RBAC 91 — aviação geral)
    assert plan.contingency_l == 0.0
    assert plan.alternate_leg is None
    assert plan.minimum_l == pytest.approx(main.total_l + plan.reserve_l)


def test_vfr_night_reserve_is_45min(aircraft) -> None:
    plan = FuelPlanner(aircraft, make_flight(period="night")).plan()
    assert plan.reserve_minutes == 45
    assert plan.reserve_l == pytest.approx(aircraft.fuel.cruise_lph * 0.75)
    # VFR noturno também sem contingência
    assert plan.contingency_l == 0.0


def test_ifr_includes_alternate_and_45min(aircraft) -> None:
    plan = FuelPlanner(
        aircraft, make_flight(rules="ifr", alternate="SBGR")
    ).plan()
    alternate = plan.alternate_leg

    assert alternate is not None
    assert plan.reserve_minutes == 45
    assert plan.minimum_l == pytest.approx(
        plan.main_leg.total_l
        + alternate.airborne_l
        + plan.reserve_l
        + plan.contingency_l
    )
    # alternativa nao paga taxi novamente
    assert alternate.taxi_l == 0.0


def test_ifr_without_alternate_raises(aircraft) -> None:
    with pytest.raises(ValueError):
        FuelPlanner(aircraft, make_flight(rules="ifr", alternate=None)).plan()


def test_extra_and_endurance(aircraft) -> None:
    planner = FuelPlanner(aircraft, make_flight(), extra_fuel_l=20)
    plan = planner.plan()
    block = planner.block_l(plan)
    endurance = planner.endurance_min(plan)

    assert block == pytest.approx(plan.minimum_l + 20)
    assert endurance == pytest.approx(
        (block - plan.main_leg.taxi_l) / aircraft.fuel.cruise_lph * 60
    )


def test_units() -> None:
    assert hhmm(95) == "01:35"
    assert hhmm(0) == "00:00"
    assert liters_to_kg(100, 0.71) == pytest.approx(71.0)


def test_airport_position_case_insensitive() -> None:
    assert airport_position("sbsp").icao == "SBSP"
