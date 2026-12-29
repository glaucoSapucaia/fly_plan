"""Testes do VfrChecker (GO/NO-GO VFR)."""
from __future__ import annotations

import datetime as dt
from datetime import timezone

import pytest

from weather.models.go_nogo import GoNoGoStatus
from weather.services.metar_parser import parse_metar
from weather.services.taf_parser import parse_taf
from weather.services.vfr_checker import VfrChecker


@pytest.fixture
def checker():
    return VfrChecker()


# ---------------------------------------------------------------------------
# check_metar
# ---------------------------------------------------------------------------

def test_cavok_go(checker):
    metar = parse_metar("SBSP 291200Z 15008KT CAVOK 24/18 Q1018")
    result = checker.check_metar(metar, "day", "D")
    assert result.status == GoNoGoStatus.GO


def test_low_ceiling_nogo(checker):
    # Teto 1000 ft < 1500 ft mínimo Classe D diurno
    metar = parse_metar("SBPA 291200Z 20010KT 9999 BKN010 20/18 Q1012")
    result = checker.check_metar(metar, "day", "D")
    assert result.status == GoNoGoStatus.NO_GO
    assert any("teto" in r for r in result.reasons)


def test_low_vis_nogo(checker):
    # Vis 3000 m < 5000 m mínimo Classe D diurno
    metar = parse_metar("SBPA 291200Z 20010KT 3000 BKN020 20/18 Q1012")
    result = checker.check_metar(metar, "day", "D")
    assert result.status == GoNoGoStatus.NO_GO
    assert any("visibilidade" in r for r in result.reasons)


def test_marginal_ceiling_caution(checker):
    # Teto 1700 ft está entre 1500 (mín) e 1800 (120% de 1500) → CAUTION
    metar = parse_metar("SBSP 291200Z 15008KT 9999 BKN017 24/18 Q1018")
    result = checker.check_metar(metar, "day", "D")
    assert result.status == GoNoGoStatus.CAUTION
    assert any("próximo" in w for w in result.warnings)


def test_ts_nogo(checker):
    metar = parse_metar("SBFI 291200Z 14008KT 9999 FEW025 TS 25/20 Q1013")
    result = checker.check_metar(metar, "day", "D")
    assert result.status == GoNoGoStatus.NO_GO
    assert any("TS" in r or "CB" in r for r in result.reasons)


def test_night_class_d_vis(checker):
    # Noturno Classe D: mínimo 8000 m → vis 7000 m = NO-GO
    metar = parse_metar("SBSP 291200Z 15008KT 7000 FEW020 24/18 Q1018")
    result = checker.check_metar(metar, "night", "D")
    assert result.status == GoNoGoStatus.NO_GO
    assert any("visibilidade" in r for r in result.reasons)


def test_class_g_low_day_no_ceiling_required(checker):
    # Classe G baixo (G_low), diurno: sem mínimo de teto, vis 2000 m (acima dos 1500 m mínimos) → GO
    metar = parse_metar("SBSP 291200Z VRB03KT 2000 BKN005 22/21 Q1015")
    result = checker.check_metar(metar, "day", "G_low")
    assert result.status == GoNoGoStatus.GO


def test_vfr_clear_conditions(checker):
    metar = parse_metar("SBGR 291200Z 14010KT 9999 FEW030 23/17 Q1018")
    result = checker.check_metar(metar, "day", "D")
    assert result.status == GoNoGoStatus.GO
    assert result.reasons == []


# ---------------------------------------------------------------------------
# check_taf
# ---------------------------------------------------------------------------

_W_FROM = dt.datetime(2026, 12, 29, 14, 0, tzinfo=timezone.utc)
_W_TO   = dt.datetime(2026, 12, 29, 16, 0, tzinfo=timezone.utc)


def test_taf_prob30_ts_caution(checker):
    taf = parse_taf(
        "TAF SBFI 291100Z 2912/3012 14008KT 9999 FEW025 BKN080 "
        "PROB30 2913/2917 15015KT 3000 TSRA BKN010"
    )
    result = checker.check_taf(taf, _W_FROM, _W_TO, "day", "D")
    assert result.status in (GoNoGoStatus.CAUTION, GoNoGoStatus.NO_GO)


def test_taf_low_ceiling_nogo(checker):
    taf = parse_taf(
        "TAF SBPA 291100Z 2912/3012 20010KT 9999 FEW020 "
        "TEMPO 2913/2917 20015KT 2000 RA BKN008 OVC020"
    )
    result = checker.check_taf(taf, _W_FROM, _W_TO, "day", "D")
    # Pior teto na janela: BKN008 = 800 ft < 1500 ft → NO-GO
    assert result.status == GoNoGoStatus.NO_GO
