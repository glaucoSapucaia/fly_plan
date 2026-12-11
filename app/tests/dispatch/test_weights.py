from tests.dispatch.test_models import make_aircraft, make_flight

from dispatch.services.fuel import FuelPlanner
from dispatch.services.weights import compute_weights


def test_weight_summary_flags() -> None:
    aircraft = make_aircraft()
    flight = make_flight(pilot_kg=80, pax_kg=[75, 70], baggage_kg=10)

    # vazio 680 + piloto 80 + pax 145 + bag 10 = 915 kg ZFW
    weights = compute_weights(aircraft, flight, block_fuel_l=100, burn_to_destination_l=50)

    assert weights.zfw_kg == 915
    # 100 L * 0.71 = 71 kg -> TOW 986
    assert weights.tow_kg == 986
    # pouso: TOW - 50 L queimados (35.5 kg) = 950.5
    assert weights.lw_kg == 950.5
    assert weights.ok
    assert all(check.margin_kg > 0 for check in weights.checks)


def test_weight_summary_exceeds_mtow() -> None:
    aircraft = make_aircraft()
    flight = make_flight(pilot_kg=100, pax_kg=[90, 85, 80], baggage_kg=40)

    weights = compute_weights(aircraft, flight, block_fuel_l=150, burn_to_destination_l=60)

    # ZFW 680+100+255+40 = 1075 > MZFW 1050
    zfw_check = next(c for c in weights.checks if c.label == "MZFW")
    assert zfw_check.exceeded
    assert not weights.ok


def test_planner_and_weights_integration() -> None:
    aircraft = make_aircraft()
    flight = make_flight()
    planner = FuelPlanner(aircraft, flight)
    plan = planner.plan()
    block = planner.block_l(plan)

    weights = compute_weights(
        aircraft, flight, block_fuel_l=block, burn_to_destination_l=plan.main_leg.total_l
    )
    assert weights.tow_kg >= weights.zfw_kg
    assert weights.lw_kg <= weights.tow_kg
