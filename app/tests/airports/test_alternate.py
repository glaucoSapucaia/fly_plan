"""Testes do AlternateFinder e do AirportRepository."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from airports.models.airport import Airport, AirportDatabase, Runway
from airports.services.alternate import AlternateFinder
from airports.storage.repo import AirportRepository, UnknownAirport
from dispatch.models.aircraft import Aircraft, FuelProfile, WeightLimits


# ---------------------------------------------------------------------------
# Fixtures helpers
# ---------------------------------------------------------------------------

def _fuel() -> FuelProfile:
    return FuelProfile(
        taxi_lph=10, climb_lph=40, cruise_lph=30, descent_lph=15,
        cruise_tas_kt=110, climb_time_min=10, climb_distance_nm=12,
        descent_time_min=10, descent_distance_nm=15,
    )


def _aircraft(engine_type: str = "piston") -> Aircraft:
    return Aircraft(
        registration="PR-TST",
        model="Test",
        engine_type=engine_type,
        category="A",
        vs_kt=40,
        vref_kt=65,
        fuel=_fuel(),
        weights=WeightLimits(empty_kg=680, mtow_kg=1111, mlw_kg=1111, mzfw_kg=1050, fuel_capacity_l=144),
        equipment=["GNSS", "VOR"],
    )


def _db_with_airports(airports: list[dict], cycle: str = "2613") -> dict:
    return {
        "airac_cycle": cycle,
        "airac_effective_date": "2099-01-01",  # nunca expira nos testes
        "airac_expiry_date": "2099-01-28",
        "airports": airports,
    }


def _make_repo(airports: list[dict]) -> tuple[AirportRepository, tempfile.TemporaryDirectory]:
    """Retorna (repo, tmpdir). Chame tmpdir.cleanup() após o uso, ou use como context manager."""
    db = _db_with_airports(airports)
    tmpdir = tempfile.TemporaryDirectory()
    path = Path(tmpdir.name) / "rotaer_2613.json"
    path.write_text(json.dumps(db), encoding="utf-8")
    return AirportRepository(data_dir=Path(tmpdir.name)), tmpdir


# ---------------------------------------------------------------------------
# AirportRepository
# ---------------------------------------------------------------------------

def test_repo_get_known():
    repo, tmp = _make_repo([{
        "icao": "SBSP", "name": "Congonhas", "city": "SP", "uf": "SP",
        "lat": -23.6, "lon": -46.6, "runways": [], "iap_available": [],
    }])
    try:
        a = repo.get("SBSP")
        assert a.icao == "SBSP"
    finally:
        tmp.cleanup()


def test_repo_get_case_insensitive():
    repo, tmp = _make_repo([{
        "icao": "SBSP", "name": "Congonhas", "city": "SP", "uf": "SP",
        "lat": -23.6, "lon": -46.6, "runways": [], "iap_available": [],
    }])
    try:
        a = repo.get("sbsp")
        assert a.icao == "SBSP"
    finally:
        tmp.cleanup()


def test_repo_get_unknown():
    repo, tmp = _make_repo([])
    try:
        with pytest.raises(UnknownAirport):
            repo.get("XXXX")
    finally:
        tmp.cleanup()


def test_repo_no_stale_warning_future_date():
    repo, tmp = _make_repo([])
    try:
        assert repo.stale_warning is None
    finally:
        tmp.cleanup()


def test_repo_stale_warning_past_date():
    db = {
        "airac_cycle": "2601",
        "airac_effective_date": "2026-01-01",
        "airac_expiry_date": "2026-01-28",  # passado
        "airports": [],
    }
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "rotaer_2601.json"
        path.write_text(json.dumps(db), encoding="utf-8")
        repo = AirportRepository(data_dir=Path(tmp))
        assert repo.stale_warning is not None
        assert "desatualizado" in repo.stale_warning


# ---------------------------------------------------------------------------
# AlternateFinder
# ---------------------------------------------------------------------------

_DEST = {
    "icao": "SBSP", "name": "Congonhas", "city": "SP", "uf": "SP",
    "lat": -23.6266, "lon": -46.6554,
    "runways": [{"designator": "17R/35L", "lda_m": 1900, "width_m": 45}],
    "iap_available": ["ILS", "RNP"],
}

# Aeródromo elegível: 50 NM de SBSP, tem RNP (match com GNSS da aeronave), pista OK
_ALT_CLOSE = {
    "icao": "SBKP", "name": "Viracopos", "city": "Campinas", "uf": "SP",
    "lat": -23.0074, "lon": -47.1345,
    "runways": [{"designator": "15/33", "lda_m": 3000, "width_m": 60}],
    "iap_available": ["RNP"],
}

# Aeródromo fora do raio (> 100 NM de SBSP em linha reta)
_ALT_FAR = {
    "icao": "SBSV", "name": "Salvador", "city": "Salvador", "uf": "BA",
    "lat": -12.9086, "lon": -38.3225,
    "runways": [{"designator": "10/28", "lda_m": 3000, "width_m": 60}],
    "iap_available": ["ILS", "RNP"],
}

# Sem IAP compatível
_ALT_NO_IAP = {
    "icao": "SDXX", "name": "Sem IAP", "city": "Cidade", "uf": "SP",
    "lat": -23.5, "lon": -46.9,
    "runways": [{"designator": "10/28", "lda_m": 2000, "width_m": 30}],
    "iap_available": ["NDB"],  # aeronave não tem NDB
}


def test_alternate_finds_eligible():
    repo, tmp = _make_repo([_DEST, _ALT_CLOSE, _ALT_FAR])
    try:
        ac = _aircraft()
        finder = AlternateFinder(repo)
        candidates = finder.find("SBSP", ac)
        icaos = [c.airport.icao for c in candidates]
        assert "SBKP" in icaos
        assert "SBSV" not in icaos  # fora do raio
        assert "SBSP" not in icaos  # não pode ser o próprio destino
    finally:
        tmp.cleanup()


def test_alternate_excludes_no_iap():
    repo, tmp = _make_repo([_DEST, _ALT_NO_IAP])
    try:
        ac = _aircraft()
        finder = AlternateFinder(repo)
        candidates = finder.find("SBSP", ac)
        icaos = [c.airport.icao for c in candidates]
        assert "SDXX" not in icaos
    finally:
        tmp.cleanup()


def test_alternate_suggest_returns_first():
    repo, tmp = _make_repo([_DEST, _ALT_CLOSE, _ALT_FAR])
    try:
        ac = _aircraft()
        finder = AlternateFinder(repo)
        best = finder.suggest("SBSP", ac)
        assert best is not None
        assert best.airport.icao == "SBKP"
    finally:
        tmp.cleanup()


def test_alternate_suggest_none_when_empty():
    repo, tmp = _make_repo([_DEST])  # só o destino, sem alternativas
    try:
        ac = _aircraft()
        finder = AlternateFinder(repo)
        result = finder.suggest("SBSP", ac)
        assert result is None
    finally:
        tmp.cleanup()


def test_alternate_turboprop_wider_radius():
    # Turboprop: raio 200 NM → Salvador fica a ~1200 NM de SBSP, além dos 200 NM
    repo, tmp = _make_repo([_DEST, _ALT_FAR])
    try:
        ac = _aircraft(engine_type="turboprop")
        finder = AlternateFinder(repo)
        candidates = finder.find("SBSP", ac)
        icaos = [c.airport.icao for c in candidates]
        assert "SBSV" not in icaos
    finally:
        tmp.cleanup()
