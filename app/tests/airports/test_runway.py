"""Testes do RunwayChecker: comprimento, PCN e largura."""

from __future__ import annotations

import pytest

from airports.models.airport import Runway
from airports.models.runway_check import CheckStatus
from airports.services.runway import RunwayChecker
from dispatch.models.aircraft import Aircraft, FuelProfile, WeightLimits


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _fuel() -> FuelProfile:
    return FuelProfile(
        taxi_lph=10, climb_lph=40, cruise_lph=30, descent_lph=15,
        cruise_tas_kt=110, climb_time_min=10, climb_distance_nm=12,
        descent_time_min=10, descent_distance_nm=15,
    )


def _weights(mtow: float = 1111) -> WeightLimits:
    return WeightLimits(empty_kg=680, mtow_kg=mtow, mlw_kg=mtow, mzfw_kg=1050, fuel_capacity_l=144)


def _aircraft(mtow: float = 1111, category: str = "A", vref: float = 65, acn: float | None = None) -> Aircraft:
    return Aircraft(
        registration="PR-TST",
        model="Test",
        engine_type="piston",
        category=category,
        vs_kt=40,
        vref_kt=vref,
        fuel=_fuel(),
        weights=_weights(mtow),
        equipment=["GNSS", "VOR"],
        acn=acn,
    )


def _runway(lda: float = 1500, width: float = 30, pcn: int | None = 40) -> Runway:
    return Runway(designator="10/28", lda_m=lda, width_m=width, pcn=pcn)


# ---------------------------------------------------------------------------
# Testes de comprimento
# ---------------------------------------------------------------------------

def test_length_ok_dry():
    # vref=65 kt → dist ≈ 380 m (decel 0,15g); LDA 1500 / 1.25 = 1200 m → OK com folga
    ac = _aircraft(vref=65)
    checker = RunwayChecker(ac)
    result = checker.check("SBSP", _runway(lda=1500), condition="dry")
    item = next(i for i in result.items if i.item == "length")
    assert item.status == CheckStatus.OK


def test_length_ok_wet():
    # LDA 1500 / 1.43 ≈ 1049 m; dist ≈ 380 m → OK
    ac = _aircraft(vref=65)
    checker = RunwayChecker(ac)
    result = checker.check("SBSP", _runway(lda=1500), condition="wet")
    item = next(i for i in result.items if i.item == "length")
    assert item.status == CheckStatus.OK


def test_length_imperative():
    # vref=130 kt → dist ≈ 1520 m (decel 0,15g); LDA 500 / 1.25 = 400 m → IMPERATIVE
    ac = _aircraft(vref=130)
    checker = RunwayChecker(ac)
    result = checker.check("SBSP", _runway(lda=500), condition="dry")
    item = next(i for i in result.items if i.item == "length")
    assert item.status == CheckStatus.IMPERATIVE


# ---------------------------------------------------------------------------
# Testes de PCN
# ---------------------------------------------------------------------------

def test_pcn_skipped_light_aircraft():
    # MTOW 1111 kg < 5700 kg → PCN não obrigatório
    ac = _aircraft(mtow=1111)
    checker = RunwayChecker(ac)
    result = checker.check("SBSP", _runway(pcn=10))
    item = next(i for i in result.items if i.item == "pcn")
    assert item.status == CheckStatus.SKIPPED


def test_pcn_skipped_no_acn():
    # MTOW > 5700 mas ACN não cadastrado → SKIPPED com aviso
    ac = _aircraft(mtow=7000, acn=None)
    checker = RunwayChecker(ac)
    result = checker.check("SBSP", _runway(pcn=30))
    item = next(i for i in result.items if i.item == "pcn")
    assert item.status == CheckStatus.SKIPPED
    assert "AFM" in item.note


def test_pcn_ok():
    # PCN 50 >= ACN 12 → OK
    ac = _aircraft(mtow=7000, acn=12.0)
    checker = RunwayChecker(ac)
    result = checker.check("SBSP", _runway(pcn=50))
    item = next(i for i in result.items if i.item == "pcn")
    assert item.status == CheckStatus.OK


def test_pcn_imperative():
    # PCN 10 < ACN 18 → IMPERATIVE
    ac = _aircraft(mtow=9000, acn=18.0)
    checker = RunwayChecker(ac)
    result = checker.check("SBSP", _runway(pcn=10))
    item = next(i for i in result.items if i.item == "pcn")
    assert item.status == CheckStatus.IMPERATIVE


# ---------------------------------------------------------------------------
# Testes de largura
# ---------------------------------------------------------------------------

def test_width_ok_cat_a():
    # Categoria A: mínimo 18 m; pista 30 m → OK
    ac = _aircraft(category="A")
    checker = RunwayChecker(ac)
    result = checker.check("SBSP", _runway(width=30))
    item = next(i for i in result.items if i.item == "width")
    assert item.status == CheckStatus.OK


def test_width_imperative_cat_b():
    # Categoria B: mínimo 23 m; pista 18 m → IMPERATIVE
    ac = _aircraft(category="B")
    checker = RunwayChecker(ac)
    result = checker.check("SBSP", _runway(width=18))
    item = next(i for i in result.items if i.item == "width")
    assert item.status == CheckStatus.IMPERATIVE


def test_width_caution_cat_b():
    # Categoria B: mínimo 23 m; pista 24 m → margem 4,3% < 10% → CAUTION
    ac = _aircraft(category="B")
    checker = RunwayChecker(ac)
    result = checker.check("SBSP", _runway(width=24))
    item = next(i for i in result.items if i.item == "width")
    assert item.status == CheckStatus.CAUTION
