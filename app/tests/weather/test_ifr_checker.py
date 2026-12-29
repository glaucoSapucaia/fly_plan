"""Testes do IfrChecker (viabilidade de aproximação IFR)."""
from __future__ import annotations

import datetime as dt
from datetime import timezone

import pytest

from weather.models.go_nogo import ApproachStatus
from weather.services.taf_parser import parse_taf
from weather.services.ifr_checker import IfrChecker


# ---------------------------------------------------------------------------
# Tabela de mínimos de teste (desacoplada do JSON real)
# ---------------------------------------------------------------------------

_TEST_MINIMA = {
    "SBSP": {
        "ILS17R": {
            "A": {"da_ft": 200, "vis_m": 550},
            "B": {"da_ft": 200, "vis_m": 550},
            "C": {"da_ft": 200, "vis_m": 600},
            "D": {"da_ft": 200, "vis_m": 600},
        },
        "RNP17R": {
            "A": {"da_ft": 400, "vis_m": 1200},
            "B": {"da_ft": 400, "vis_m": 1200},
            "C": {"da_ft": 440, "vis_m": 1400},
            "D": {"da_ft": 440, "vis_m": 1400},
        },
    }
}

# Janela ETA ± 1h centrada nas 15Z do dia 29
_ETA_FROM = dt.datetime(2026, 12, 29, 14, 0, tzinfo=timezone.utc)
_ETA_TO   = dt.datetime(2026, 12, 29, 16, 0, tzinfo=timezone.utc)


@pytest.fixture
def checker():
    return IfrChecker(_TEST_MINIMA)


def _taf_with_ceiling(ceiling_code: str, vis: str = "9999") -> object:
    """Cria TAF simples com teto e vis especificados, cobrindo a janela de teste."""
    return parse_taf(
        f"TAF SBSP 291100Z 2912/3012 15008KT {vis} {ceiling_code} 24/18 Q1018"
    )


# ---------------------------------------------------------------------------
# Testes
# ---------------------------------------------------------------------------

def test_operable_good_margins(checker):
    # Teto 1500 ft (>>200 ft DA + 200 ft folga) e vis 9999 m → OPERÁVEL
    taf = _taf_with_ceiling("BKN015", "9999")
    results = checker.check("SBSP", taf, _ETA_FROM, _ETA_TO, "A")
    ils = next(r for r in results if r.procedure == "ILS17R")
    assert ils.status == ApproachStatus.OPERABLE


def test_marginal_just_above_minimums(checker):
    # Teto 300 ft (DA=200, folga 50% mas vis 600 m vs 550 mín → margem 9% < 20%) → MARGEM MENOR
    taf = _taf_with_ceiling("BKN003", "600")
    results = checker.check("SBSP", taf, _ETA_FROM, _ETA_TO, "A")
    ils = next(r for r in results if r.procedure == "ILS17R")
    # Teto 300 ft ≥ 200 DA mas < 200+200=400 → MARGINAL
    assert ils.status == ApproachStatus.MARGINAL


def test_below_minimums_ceiling(checker):
    # Teto 100 ft < DA 200 ft → ABAIXO DOS MÍNIMOS
    taf = _taf_with_ceiling("OVC001", "9999")
    results = checker.check("SBSP", taf, _ETA_FROM, _ETA_TO, "A")
    ils = next(r for r in results if r.procedure == "ILS17R")
    assert ils.status == ApproachStatus.BELOW_MINIMUMS


def test_below_minimums_vis(checker):
    # Teto OK mas vis 400 m < 550 m → ABAIXO DOS MÍNIMOS
    taf = _taf_with_ceiling("BKN015", "0400")
    results = checker.check("SBSP", taf, _ETA_FROM, _ETA_TO, "A")
    ils = next(r for r in results if r.procedure == "ILS17R")
    assert ils.status == ApproachStatus.BELOW_MINIMUMS


def test_no_data_unknown_airport(checker):
    taf = _taf_with_ceiling("BKN015")
    results = checker.check("XXXX", taf, _ETA_FROM, _ETA_TO, "A")
    assert len(results) == 1
    assert results[0].status == ApproachStatus.NO_DATA


def test_category_b_uses_b_minima(checker):
    # Cat B tem os mesmos mínimos que Cat A para ILS17R, mas RNP17R mantém 1200 m
    taf = _taf_with_ceiling("BKN015", "9999")
    results = checker.check("SBSP", taf, _ETA_FROM, _ETA_TO, "B")
    rnp = next(r for r in results if r.procedure == "RNP17R")
    assert rnp.min_vis_m == 1200


def test_margin_ceiling_pct_calculated(checker):
    # Teto 800 ft, DA 200 ft → margem = (800-200)/200 * 100 = 300%
    taf = _taf_with_ceiling("BKN008", "9999")
    results = checker.check("SBSP", taf, _ETA_FROM, _ETA_TO, "A")
    ils = next(r for r in results if r.procedure == "ILS17R")
    assert ils.margin_ceiling_pct is not None
    assert abs(ils.margin_ceiling_pct - 300.0) < 1.0


def test_not_recommended_tempo_below(checker):
    # Base OK mas TEMPO na janela cai abaixo do mínimo
    taf = parse_taf(
        "TAF SBSP 291100Z 2912/3012 15010KT 9999 BKN015 "
        "TEMPO 2914/2917 15015KT 0400 OVC001"
    )
    results = checker.check("SBSP", taf, _ETA_FROM, _ETA_TO, "A")
    ils = next(r for r in results if r.procedure == "ILS17R")
    # TEMPO traz teto 100 ft e vis 400 m → worst_ceiling=100 ft < DA=200 → BELOW
    assert ils.status in (ApproachStatus.BELOW_MINIMUMS, ApproachStatus.NOT_RECOMMENDED)


def test_window_outside_taf_uses_base(checker):
    # Janela no futuro mas TAF base cobre tudo (valid_from/to = None em BASE)
    taf = _taf_with_ceiling("BKN015", "9999")
    far_from = dt.datetime(2026, 12, 30, 20, 0, tzinfo=timezone.utc)
    far_to   = dt.datetime(2026, 12, 30, 22, 0, tzinfo=timezone.utc)
    results = checker.check("SBSP", taf, far_from, far_to, "A")
    # Deve retornar resultados (BASE cobre tudo)
    assert len(results) >= 1


# ---------------------------------------------------------------------------
# Regressão: integração com a tabela real de mínimos (repositório)
# ---------------------------------------------------------------------------

def test_repo_minima_table_is_keyed_by_icao():
    from weather.storage.repo import WeatherRepository

    table = WeatherRepository().iap_minima_table()
    # Tabela completa (não subdicionário de um único aeródromo) — o IfrChecker
    # resolve o aeródromo pela chave ICAO; subdicionário causava SEM DADOS.
    assert "SBKP" in table
    assert set(table["SBKP"].keys()) == {"ILS15", "ILS33", "RNP15", "RNP33", "VOR15"}


def test_check_with_full_real_table_returns_procedures():
    from weather.storage.repo import WeatherRepository

    repo = WeatherRepository()
    taf = repo.get_taf("SBKP")
    assert taf is not None
    checker = IfrChecker(repo.iap_minima_table())
    w_from = dt.datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    w_to = dt.datetime(2026, 12, 29, 14, 0, tzinfo=timezone.utc)
    results = checker.check("SBKP", taf, w_from, w_to, "A")
    procedures = {r.procedure for r in results}
    assert procedures == {"ILS15", "ILS33", "RNP15", "RNP33", "VOR15"}
    assert all(r.status == ApproachStatus.OPERABLE for r in results)
    # Subdicionário passado por engano (regressão do bug SEM DADOS) não resolve:
    bad = IfrChecker(repo.get_iap_minima("SBKP"))
    bad_results = bad.check("SBKP", taf, w_from, w_to, "A")
    assert bad_results[0].status == ApproachStatus.NO_DATA
