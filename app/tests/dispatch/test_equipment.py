from tests.dispatch.test_models import make_aircraft

from dispatch.services.equipment import missing_for_ifr


def test_complete_equipment_passes() -> None:
    aircraft = make_aircraft(equipment=["GNSS", "VOR"])
    assert missing_for_ifr(aircraft) == []


def test_equipment_match_is_case_insensitive() -> None:
    aircraft = make_aircraft(equipment=["gnss ", " vor"])
    assert missing_for_ifr(aircraft) == []


def test_missing_items_are_listed_in_order() -> None:
    aircraft = make_aircraft(equipment=["DME"])
    missing = missing_for_ifr(aircraft)
    assert missing == ["GNSS", "VOR"]


def test_empty_equipment_lists_all_base_items() -> None:
    aircraft = make_aircraft(equipment=[])
    assert missing_for_ifr(aircraft) == ["GNSS", "VOR"]
