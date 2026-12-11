from dispatch.models.aircraft import Aircraft
from dispatch.models.flight import Flight

import datetime as dt

import pytest


def make_aircraft(**overrides) -> Aircraft:
    base = dict(
        registration="PR-TST",
        model="teste",
        category="A",
        vs_kt=40,
        vy_kt=74,
        fuel=dict(
            taxi_lph=8,
            climb_lph=40,
            cruise_lph=30,
            descent_lph=15,
            cruise_tas_kt=110,
            climb_time_min=10,
            climb_distance_nm=12,
            descent_time_min=10,
            descent_distance_nm=15,
            taxi_time_min=8,
            fuel_density_kg_per_l=0.71,
        ),
        weights=dict(
            empty_kg=680,
            mtow_kg=1111,
            mlw_kg=1111,
            mzfw_kg=1050,
            fuel_capacity_l=144,
        ),
    )
    base.update(overrides)
    return Aircraft.model_validate(base)


def make_flight(**overrides) -> Flight:
    base = dict(
        registration="PR-TST",
        origin="SBSP",
        destination="SBKP",
        eobt=dt.datetime(2026, 12, 11, 12, 0),
        rules="vfr",
        period="day",
        pilot_kg=80,
        pax_kg=[75, 70],
        baggage_kg=10,
    )
    base.update(overrides)
    return Flight.model_validate(base)


@pytest.fixture(scope="module")
def aircraft() -> Aircraft:
    return make_aircraft()


def test_aircraft_rejects_empty_above_mtow() -> None:
    with pytest.raises(ValueError):
        make_aircraft(weights=dict(empty_kg=1200, mtow_kg=1111, mlw_kg=1111, mzfw_kg=1050, fuel_capacity_l=144))


def test_aircraft_rejects_vy_below_vs() -> None:
    with pytest.raises(ValueError):
        make_aircraft(vs_kt=40, vy_kt=35)


def test_flight_normalizes_icao() -> None:
    flight = make_flight(origin="sbsp", destination="sbkp")
    assert flight.origin == "SBSP"
    assert flight.destination == "SBKP"
    assert flight.pax_count == 2
    assert flight.pax_total_kg == 145


def test_flight_rejects_bad_icao() -> None:
    with pytest.raises(ValueError):
        make_flight(destination="123")
