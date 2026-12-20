"""Testes dos modelos Airport, Runway, AirportDatabase e RunwayCheckResult."""

from __future__ import annotations

import datetime as dt

import pytest

from airports.models.airport import Airport, AirportDatabase, Runway
from airports.models.runway_check import CheckStatus, RunwayCheckResult, RunwayItemResult


# ---------------------------------------------------------------------------
# Airport / Runway
# ---------------------------------------------------------------------------

def _make_runway(**kwargs) -> Runway:
    defaults = dict(designator="10/28", lda_m=2000, width_m=45, pcn=50, surface="ASPH")
    defaults.update(kwargs)
    return Runway(**defaults)


def _make_airport(**kwargs) -> Airport:
    defaults = dict(
        icao="SBSP",
        name="Congonhas",
        city="São Paulo",
        uf="SP",
        lat=-23.6266,
        lon=-46.6554,
        elevation_ft=2631,
        iap_available=["ILS", "RNP"],
        has_fuel=True,
        has_lighting=True,
    )
    defaults.update(kwargs)
    return Airport(**defaults)


def test_airport_basic():
    a = _make_airport()
    assert a.icao == "SBSP"
    assert a.has_fuel is True


def test_runway_basic():
    r = _make_runway(lda_m=1800, width_m=30, pcn=40)
    assert r.lda_m == 1800
    assert r.pcn == 40


def test_airport_database_expiry():
    db = AirportDatabase(
        airac_cycle="2613",
        airac_effective_date="2026-11-27",
        airac_expiry_date="2026-12-25",
        airports=[_make_airport()],
    )
    assert db.expiry() == dt.date(2026, 12, 25)


def test_airport_database_is_current_false():
    # Data de expiração no passado
    db = AirportDatabase(
        airac_cycle="2601",
        airac_effective_date="2026-01-01",
        airac_expiry_date="2026-01-28",
        airports=[],
    )
    assert db.is_current() is False


# ---------------------------------------------------------------------------
# RunwayCheckResult
# ---------------------------------------------------------------------------

def _item(status: CheckStatus, item: str = "length") -> RunwayItemResult:
    return RunwayItemResult(item=item, status=status)


def test_overall_ok():
    result = RunwayCheckResult(
        airport_icao="SBSP",
        runway_designator="10/28",
        aircraft_registration="PR-ABC",
        items=[_item(CheckStatus.OK, "length"), _item(CheckStatus.SKIPPED, "pcn"), _item(CheckStatus.OK, "width")],
    )
    assert result.overall == CheckStatus.OK
    assert result.is_ok is True


def test_overall_caution():
    result = RunwayCheckResult(
        airport_icao="SBSP",
        runway_designator="10/28",
        aircraft_registration="PR-ABC",
        items=[_item(CheckStatus.OK, "length"), _item(CheckStatus.CAUTION, "width"), _item(CheckStatus.SKIPPED, "pcn")],
    )
    assert result.overall == CheckStatus.CAUTION
    assert result.is_ok is False


def test_overall_imperative():
    result = RunwayCheckResult(
        airport_icao="SBSP",
        runway_designator="10/28",
        aircraft_registration="PR-ABC",
        items=[_item(CheckStatus.OK, "length"), _item(CheckStatus.IMPERATIVE, "width"), _item(CheckStatus.SKIPPED, "pcn")],
    )
    assert result.overall == CheckStatus.IMPERATIVE
    assert result.is_ok is False
