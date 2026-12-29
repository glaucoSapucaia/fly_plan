"""Testes do parser de METAR."""
from __future__ import annotations

import pytest

from weather.services.metar_parser import parse_metar, decode_metar_text


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def metar_vfr():
    return parse_metar("SBSP 291200Z 15008KT 9999 FEW020 BKN080 24/18 Q1018")

@pytest.fixture
def metar_cavok():
    return parse_metar("SBGR 291200Z 14010KT CAVOK 23/17 Q1018")

@pytest.fixture
def metar_ts():
    return parse_metar("SBFI 291200Z 14008KT 9999 FEW025 BKN080 TS 25/20 Q1013")

@pytest.fixture
def metar_low():
    """Teto baixo e vis reduzida."""
    return parse_metar("SBPA 291200Z 20012KT 1500 -RA BKN005 OVC020 18/17 Q1010")

@pytest.fixture
def metar_vrb():
    return parse_metar("SBBR 291200Z VRB03KT 9999 FEW040 24/14 Q1017")

@pytest.fixture
def metar_gust():
    return parse_metar("SBSP 291200Z 15020G30KT 9999 FEW020 25/18 Q1017")

@pytest.fixture
def metar_rwy():
    return parse_metar("SBGL 291200Z 10010KT 9999 FEW020 R10/CLRD70 R28/590095 26/21 Q1015")

@pytest.fixture
def metar_neg_temp():
    return parse_metar("SBCT 010600Z 18006KT 9999 FEW020 M05/M12 Q1025")


# ---------------------------------------------------------------------------
# Testes de parsing
# ---------------------------------------------------------------------------

def test_cavok_parsed(metar_cavok):
    assert metar_cavok.cavok is True
    assert metar_cavok.ceiling_ft is None
    assert metar_cavok.vis_m is None
    assert metar_cavok.station == "SBGR"


def test_ceiling_bkn(metar_vfr):
    # BKN080 → 8000 ft; FEW020 não conta para teto
    assert metar_vfr.ceiling_ft == 8000


def test_ceiling_lowest(metar_low):
    # BKN005 (500 ft) e OVC020 (2000 ft) → pega o mais baixo
    assert metar_low.ceiling_ft == 500


def test_visibility_meters(metar_vfr):
    assert metar_vfr.vis_m == 9999


def test_visibility_low(metar_low):
    assert metar_low.vis_m == 1500


def test_ts_detected(metar_ts):
    assert metar_ts.has_ts is True
    assert "TS" in metar_ts.weather


def test_no_ts_in_vfr(metar_vfr):
    assert metar_vfr.has_ts is False


def test_wind_vrb(metar_vrb):
    assert metar_vrb.wind_variable is True
    assert metar_vrb.wind_dir_deg is None
    assert metar_vrb.wind_speed_kt == 3


def test_wind_gust(metar_gust):
    assert metar_gust.wind_speed_kt == 20
    assert metar_gust.wind_gust_kt == 30


def test_runway_conditions(metar_rwy):
    assert len(metar_rwy.runway_conditions) >= 1
    runways = {rc.runway for rc in metar_rwy.runway_conditions}
    assert "10" in runways or "28" in runways


def test_qnh(metar_vfr):
    assert metar_vfr.altimeter_hpa == 1018.0


def test_negative_temperature(metar_neg_temp):
    assert metar_neg_temp.temp_c == -5.0
    assert metar_neg_temp.dewpoint_c == -12.0


def test_decode_metar_text_not_empty(metar_vfr):
    text = decode_metar_text(metar_vfr)
    assert isinstance(text, str)
    assert len(text) > 0
    assert "Vento" in text


def test_decode_metar_cavok(metar_cavok):
    text = decode_metar_text(metar_cavok)
    assert "CAVOK" in text


def test_is_prototype_flag(metar_vfr):
    assert metar_vfr.is_prototype is True
