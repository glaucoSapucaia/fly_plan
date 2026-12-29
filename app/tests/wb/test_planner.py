"""Testes do BalancePlanner (estações, CG por fase, envelope e sugestões)."""
from __future__ import annotations

import datetime as dt

import pytest

from dispatch.models.aircraft import Aircraft, FuelProfile, WeightLimits
from dispatch.models.flight import Flight
from wb.models.balance import BalanceStatus
from wb.services.planner import BalancePlanner


# ---------------------------------------------------------------------------
# Fixtures e construtores
# ---------------------------------------------------------------------------

_ARMS_C172 = {
    "empty": 41.3,
    "pilot": 37.0,
    "pax_fwd": 37.0,
    "pax_aft": 73.0,
    "baggage_aft": 95.0,
    "fuel": 46.5,
    "pax_fwd_seats": 2,
}

_ENVELOPE_C172 = [
    {"weight_kg": 760.0, "cg_in": 35.0},
    {"weight_kg": 930.0, "cg_in": 35.0},
    {"weight_kg": 1110.0, "cg_in": 40.0},
    {"weight_kg": 1110.0, "cg_in": 47.2},
    {"weight_kg": 760.0, "cg_in": 47.2},
]

_ENVELOPE_WIDE = [
    {"weight_kg": 760.0, "cg_in": 30.0},
    {"weight_kg": 1110.0, "cg_in": 30.0},
    {"weight_kg": 1110.0, "cg_in": 50.0},
    {"weight_kg": 760.0, "cg_in": 50.0},
]


def _aircraft(arms=_ARMS_C172, envelope=_ENVELOPE_C172, **limits) -> Aircraft:
    empty = limits.pop("empty_kg", 700.0)
    mtow = limits.pop("mtow_kg", 1110.0)
    return Aircraft(
        registration="PR-TST",
        model="teste",
        vs_kt=48.0,
        fuel=FuelProfile(
            taxi_lph=10.0, climb_lph=40.0, cruise_lph=40.0, descent_lph=15.0,
            cruise_tas_kt=120.0, climb_time_min=10.0, climb_distance_nm=12.0,
            descent_time_min=10.0, descent_distance_nm=15.0,
        ),
        weights=WeightLimits(
            empty_kg=empty,
            mtow_kg=mtow,
            mlw_kg=limits.pop("mlw_kg", mtow),
            mzfw_kg=limits.pop("mzfw_kg", mtow),
            fuel_capacity_l=limits.pop("fuel_capacity_l", 300.0),
        ),
        arms=arms,
        cg_envelope=envelope,
    )


def _flight(pax=(75.0,), bag=0.0, extra=0.0) -> Flight:
    return Flight(
        registration="PR-TST",
        origin="SBSP",
        destination="SBRJ",
        eobt=dt.datetime(2026, 12, 29, 12, 0),
        rules="vfr",
        period="day",
        pilot_kg=80.0,
        pax_kg=list(pax),
        baggage_kg=bag,
        extra_fuel_l=extra,
    )


@pytest.fixture
def planner():
    return BalancePlanner()


# ---------------------------------------------------------------------------
# CG por fase
# ---------------------------------------------------------------------------

def test_cg_math_zfw_tow_lw(planner):
    ac = _aircraft()
    fl = _flight(pax=(75.0,), bag=0.0)
    result = planner.plan(ac, fl, block_fuel_l=60.0, burn_to_destination_l=30.0)

    # Momentos: vazio 700×41.3 + piloto 80×37 + pax 75×37 (1 assento dianteiro)
    moment_zfw = 700 * 41.3 + 80 * 37.0 + 75 * 37.0
    zfw = 700 + 80 + 75
    assert result.zfw_kg == pytest.approx(zfw, abs=0.1)
    assert result.cg_zfw_in == pytest.approx(moment_zfw / zfw, abs=0.02)

    fuel_kg = 60.0 * 0.71
    tow = zfw + fuel_kg
    assert result.tow_kg == pytest.approx(tow, abs=0.1)
    assert result.cg_tow_in == pytest.approx((moment_zfw + fuel_kg * 46.5) / tow, abs=0.02)

    lw = tow - 30.0 * 0.71
    assert result.lw_kg == pytest.approx(lw, abs=0.1)
    assert result.cg_lw_in == pytest.approx(
        (moment_zfw + (fuel_kg - 30.0 * 0.71) * 46.5) / lw, abs=0.02
    )


def test_pax_distribution_fwd_then_aft(planner):
    ac = _aircraft()
    fl = _flight(pax=(75.0, 70.0, 65.0))
    result = planner.plan(ac, fl, block_fuel_l=60.0, burn_to_destination_l=30.0)

    stations = {s.label: s for s in result.stations}
    assert "Pax dianteiros (1)" in stations      # 1 assento após o piloto
    assert "Pax traseiros (2)" in stations
    assert stations["Pax dianteiros (1)"].weight_kg == pytest.approx(75.0)
    assert stations["Pax traseiros (2)"].weight_kg == pytest.approx(135.0)
    assert stations["Pax traseiros (2)"].arm_in == pytest.approx(73.0)


def test_single_pax_arm_uses_one_station(planner):
    arms = dict(_ARMS_C172)
    arms.pop("pax_fwd"); arms.pop("pax_aft"); arms.pop("pax_fwd_seats")
    arms["pax"] = 50.0
    ac = _aircraft(arms=arms, envelope=_ENVELOPE_WIDE)
    fl = _flight(pax=(75.0, 70.0))
    result = planner.plan(ac, fl, block_fuel_l=60.0, burn_to_destination_l=30.0)
    stations = {s.label: s for s in result.stations}
    assert stations["Pax dianteiros (2)"].weight_kg == pytest.approx(145.0)
    assert stations["Pax dianteiros (2)"].arm_in == pytest.approx(50.0)


# ---------------------------------------------------------------------------
# Status contra o envelope
# ---------------------------------------------------------------------------

def test_status_ok_inside_envelope(planner):
    result = planner.plan(_aircraft(envelope=_ENVELOPE_WIDE), _flight(), 60.0, 30.0)
    assert result.status == BalanceStatus.OK
    assert all(p.inside for p in result.phases)
    assert result.reasons == []
    assert result.suggestions == []


def test_status_out_aft_with_reason(planner):
    fl = _flight(pax=(), bag=120.0)
    result = planner.plan(_aircraft(envelope=_ENVELOPE_C172), fl, 60.0, 30.0)
    assert result.status == BalanceStatus.OUT_AFT
    assert any("traseiro" in r for r in result.reasons)
    assert result.phase("ZFW").inside is False


def test_status_out_fwd_with_reason(planner):
    arms = {k: v for k, v in _ARMS_C172.items() if k not in ("pax_aft", "pax_fwd_seats")}
    arms.update(empty=36.0, pilot=30.0, pax_fwd=30.0)
    fl = _flight(pax=(75.0,), bag=0.0)   # sem estação traseira: pax fica dianteiro
    envelope = [
        {"weight_kg": 760.0, "cg_in": 36.0},
        {"weight_kg": 1110.0, "cg_in": 36.0},
        {"weight_kg": 1110.0, "cg_in": 60.0},
        {"weight_kg": 760.0, "cg_in": 60.0},
    ]
    result = planner.plan(_aircraft(arms=arms, envelope=envelope), fl, 60.0, 30.0)
    assert result.status == BalanceStatus.OUT_FWD
    assert any("dianteiro" in r for r in result.reasons)


def test_sem_envelope_when_cadastro_incompleto(planner):
    ac = _aircraft(arms={}, envelope=[])
    result = planner.plan(ac, _flight(), 60.0, 30.0)
    assert result.status == BalanceStatus.NO_ENVELOPE
    assert result.warnings and "envelope" in result.warnings[0]
    assert result.cg_tow_in is None


def test_missing_station_arm_reported(planner):
    arms = {k: v for k, v in _ARMS_C172.items() if not k.startswith("baggage")}
    fl = _flight(bag=20.0)
    result = planner.plan(_aircraft(arms=arms), fl, 60.0, 30.0)
    assert result.status == BalanceStatus.NO_ENVELOPE
    assert any("bagagem" in w for w in result.warnings)


# ---------------------------------------------------------------------------
# Sugestões na ordem do PRD
# ---------------------------------------------------------------------------

def test_suggestion_reduce_baggage(planner):
    fl = _flight(pax=(), bag=120.0)
    result = planner.plan(_aircraft(envelope=_ENVELOPE_C172), fl, 60.0, 30.0)
    assert not result.ok
    assert any("bagagem" in s for s in result.suggestions)


def test_suggestion_remove_extra_fuel(planner):
    ac = _aircraft(envelope=_ENVELOPE_WIDE, mtow_kg=925.0)
    fl = _flight(pax=(75.0,), extra=30.0)
    # Bloco inclui o EXTRA: TOW passa do MTOW; sem EXTRA cabe.
    result = planner.plan(ac, fl, block_fuel_l=100.0, burn_to_destination_l=40.0)
    assert not result.ok
    assert any("EXTRA" in s for s in result.suggestions)


def test_suggestion_reduce_pax(planner):
    ac = _aircraft(envelope=_ENVELOPE_WIDE, empty_kg=830.0, mtow_kg=995.0)
    fl = _flight(pax=(75.0,))
    result = planner.plan(ac, fl, block_fuel_l=20.0, burn_to_destination_l=10.0)
    assert not result.ok
    assert any("reduzir 1 pax" in s for s in result.suggestions)


def test_suggestions_empty_when_everything_ok(planner):
    result = planner.plan(_aircraft(envelope=_ENVELOPE_WIDE), _flight(), 60.0, 30.0)
    assert result.ok
    assert result.suggestions == []


# ---------------------------------------------------------------------------
# Integração com o cadastro real (amostras de balanceamento)
# ---------------------------------------------------------------------------

def test_cg_exactly_at_limit_counts_inside(planner):
    # Todos os braços iguais ao limite traseiro: CG cai exatamente na borda e o
    # cheque aprova (comparações usam < limite dianteiro / > limite traseiro).
    arms = {"empty": 45.0, "pilot": 45.0, "pax_fwd": 45.0, "fuel": 45.0, "pax_fwd_seats": 2}
    envelope = [
        {"weight_kg": 760.0, "cg_in": 35.0},
        {"weight_kg": 1110.0, "cg_in": 35.0},
        {"weight_kg": 1110.0, "cg_in": 45.0},
        {"weight_kg": 760.0, "cg_in": 45.0},
    ]
    result = planner.plan(_aircraft(arms=arms, envelope=envelope), _flight(), 60.0, 30.0)
    assert result.cg_tow_in == pytest.approx(45.0)
    assert result.status == BalanceStatus.OK
    assert result.reasons == []


def test_catalog_c172s_balance_ok():
    from dispatch.storage.repo import AircraftRepository

    ac = AircraftRepository().load("C172S")
    fl = Flight(
        registration="C172S", origin="SBSP", destination="SBRJ",
        eobt=dt.datetime(2026, 12, 29, 12, 0), rules="vfr", period="day",
        pilot_kg=80.0, pax_kg=[75.0], baggage_kg=20.0,
    )
    result = BalancePlanner().plan(ac, fl, block_fuel_l=60.0, burn_to_destination_l=30.0)
    assert result.status == BalanceStatus.OK
    assert result.cg_tow_in is not None
    assert 35.0 <= result.cg_tow_in <= 47.2


def test_catalog_c172s_presents_stations_and_phases():
    from dispatch.storage.repo import AircraftRepository

    ac = AircraftRepository().load("C172S")
    fl = Flight(
        registration="C172S", origin="SBSP", destination="SBRJ",
        eobt=dt.datetime(2026, 12, 29, 12, 0), rules="vfr", period="day",
        pilot_kg=80.0, pax_kg=[75.0, 70.0], baggage_kg=10.0,
    )
    result = BalancePlanner().plan(ac, fl, block_fuel_l=60.0, burn_to_destination_l=30.0)
    labels = {s.label for s in result.stations}
    assert {"Aeronave vazia", "Piloto", "Combustível (decolagem)"} <= labels
    assert [p.phase for p in result.phases] == ["ZFW", "TOW", "LW"]
