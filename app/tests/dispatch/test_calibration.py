from tests.dispatch.test_models import make_aircraft

from dispatch.services.calibration import calibrate
from dispatch.services.units import parse_hhmm


def test_parse_hhmm() -> None:
    assert parse_hhmm("02:05") == 125
    assert parse_hhmm("0:45") == 45
    assert parse_hhmm("205") == 125
    assert parse_hhmm("00:00") == 0


def test_calibration_within_tolerance() -> None:
    result = calibrate(
        planned_block_l=77.4,
        planned_eet_min=121.4,
        observed_block_l=78.0,
        observed_eet_min=125.0,
    )
    assert result.within_tolerance
    assert abs(result.fuel_delta_pct) <= 1.0
    assert result.eet_delta_min == -3.6


def test_calibration_fails_on_fuel_delta() -> None:
    result = calibrate(
        planned_block_l=77.4,
        planned_eet_min=121.4,
        observed_block_l=60.0,
        observed_eet_min=121.0,
    )
    assert not result.within_tolerance
    assert result.fuel_delta_pct > 10.0


def test_calibration_fails_on_eet_delta() -> None:
    result = calibrate(
        planned_block_l=77.4,
        planned_eet_min=121.4,
        observed_block_l=77.0,
        observed_eet_min=140.0,
    )
    assert not result.within_tolerance
    assert abs(result.eet_delta_min) > 5.0
