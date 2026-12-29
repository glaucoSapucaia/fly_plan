"""Testes do parser de TAF."""
from __future__ import annotations

import datetime as dt
from datetime import timezone

import pytest

from weather.services.taf_parser import parse_taf, decode_taf_text


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def taf_simple():
    """TAF simples, sem grupos de mudança."""
    return parse_taf("TAF SBSP 291100Z 2912/3012 15008KT 9999 FEW020 BKN080")

@pytest.fixture
def taf_with_fm():
    return parse_taf(
        "TAF SBGR 291100Z 2912/3012 14010KT 9999 SCT025 "
        "FM292000 18015KT 8000 -RA BKN010 OVC030"
    )

@pytest.fixture
def taf_with_tempo():
    return parse_taf(
        "TAF SBPA 291100Z 2912/3012 20012KT 9999 FEW020 "
        "TEMPO 2914/2918 20015G25KT 2000 RA BKN008 OVC020"
    )

@pytest.fixture
def taf_prob30_ts():
    return parse_taf(
        "TAF SBFI 291100Z 2912/3012 14008KT 9999 FEW025 BKN080 "
        "TEMPO 2915/2918 15012G20KT 5000 -TSRA BKN015 "
        "PROB30 2918/2921 15015G25KT 3000 TSRA BKN010"
    )

@pytest.fixture
def taf_cavok_all():
    return parse_taf("TAF SBSV 291100Z 2912/3012 09010KT CAVOK")


# Janela de teste: cobre todo o TAF
_W_FROM = dt.datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
_W_TO   = dt.datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)

# Janela estreita: apenas período noturno (20Z–22Z)
_W_NIGHT_FROM = dt.datetime(2026, 12, 29, 20, 0, tzinfo=timezone.utc)
_W_NIGHT_TO   = dt.datetime(2026, 12, 29, 22, 0, tzinfo=timezone.utc)

# Janela fora do TAF
_W_OUT_FROM = dt.datetime(2026, 12, 31, 0, 0, tzinfo=timezone.utc)
_W_OUT_TO   = dt.datetime(2026, 12, 31, 6, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Testes
# ---------------------------------------------------------------------------

def test_simple_taf_has_base_group(taf_simple):
    assert len(taf_simple.groups) >= 1
    assert taf_simple.groups[0].group_type == "BASE"


def test_fm_group_parsed(taf_with_fm):
    group_types = [g.group_type for g in taf_with_fm.groups]
    assert "FM" in group_types


def test_fm_group_valid_from(taf_with_fm):
    fm_groups = [g for g in taf_with_fm.groups if g.group_type == "FM"]
    assert fm_groups, "Nenhum grupo FM encontrado"
    fm = fm_groups[0]
    assert fm.valid_from is not None
    # FM292000 → hora 20Z do dia 29
    assert fm.valid_from.hour == 20


def test_tempo_group_parsed(taf_with_tempo):
    group_types = [g.group_type for g in taf_with_tempo.groups]
    assert "TEMPO" in group_types


def test_tempo_group_window(taf_with_tempo):
    tempo_groups = [g for g in taf_with_tempo.groups if g.group_type == "TEMPO"]
    assert tempo_groups
    t = tempo_groups[0]
    assert t.valid_from is not None and t.valid_to is not None
    assert t.valid_from.hour == 14
    assert t.valid_to.hour == 18


def test_prob30_ts_detected(taf_prob30_ts):
    # Janela cobre o PROB30 (2918/2921)
    w_from = dt.datetime(2026, 12, 29, 17, 0, tzinfo=timezone.utc)
    w_to   = dt.datetime(2026, 12, 29, 22, 0, tzinfo=timezone.utc)
    assert taf_prob30_ts.has_prob30_ts(w_from, w_to) is True


def test_worst_ceiling_ft(taf_with_tempo):
    # Base: sem teto declarado; TEMPO tem BKN008 (800 ft) e OVC020 (2000 ft)
    # Pior na janela completa: 800 ft
    worst = taf_with_tempo.worst_ceiling_ft(_W_FROM, _W_TO)
    assert worst == 800


def test_worst_ceiling_no_ceiling(taf_simple):
    # TAF simples: FEW020 BKN080 → teto BKN080 = 8000 ft
    worst = taf_simple.worst_ceiling_ft(_W_FROM, _W_TO)
    assert worst == 8000


def test_worst_vis_cavok(taf_cavok_all):
    worst = taf_cavok_all.worst_vis_m(_W_FROM, _W_TO)
    assert worst == 9999


def test_groups_for_window_filters(taf_with_fm):
    # Janela antes do FM (antes das 20Z): só o grupo BASE deve aparecer
    w_from = dt.datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    w_to   = dt.datetime(2026, 12, 29, 19, 59, tzinfo=timezone.utc)
    groups = taf_with_fm.groups_for_window(w_from, w_to)
    types = {g.group_type for g in groups}
    assert "BASE" in types
    assert "FM" not in types


def test_decode_taf_text_not_empty(taf_simple):
    text = decode_taf_text(taf_simple)
    assert isinstance(text, str)
    assert len(text) > 0
    assert "TAF" in text


def test_is_prototype_flag(taf_simple):
    assert taf_simple.is_prototype is True
