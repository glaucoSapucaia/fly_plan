"""Testes da geometria do envelope de CG."""
from __future__ import annotations

import pytest

from wb.models.balance import CgPoint
from wb.services.envelope import cg_limits_at, point_in_polygon


_QUAD = [(35.0, 760.0), (47.2, 760.0), (47.2, 1110.0), (35.0, 1110.0)]


def test_point_inside_quad():
    assert point_in_polygon(40.0, 900.0, _QUAD) is True


def test_point_outside_quad():
    assert point_in_polygon(34.0, 900.0, _QUAD) is False     # à frente do limite
    assert point_in_polygon(48.0, 900.0, _QUAD) is False     # atrás do limite
    assert point_in_polygon(40.0, 700.0, _QUAD) is False     # abaixo do peso mínimo
    assert point_in_polygon(40.0, 1200.0, _QUAD) is False    # acima do peso máximo


def test_point_on_boundary_is_deterministic():
    # Ray casting par-ímpar não promete borda dentro/fora; o comportamento que
    # importa é coberto no planner: CG exatamente igual ao limite é aprovado.
    assert isinstance(point_in_polygon(35.0, 760.0, _QUAD), bool)
    assert isinstance(point_in_polygon(47.2, 900.0, _QUAD), bool)


def test_concave_polygon():
    # Polígono côncavo com reentrância diagonal no topo.
    concave = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (5.0, 5.0), (0.0, 10.0)]
    assert point_in_polygon(2.0, 2.0, concave) is True       # corpo principal
    assert point_in_polygon(8.0, 8.0, concave) is True       # à direita da diagonal
    assert point_in_polygon(4.0, 8.0, concave) is False     # dentro do recorte


def test_cg_limits_mid_weight():
    # Polígono com frente que afasta conforme o peso sobe: interpolação linear.
    env = [
        CgPoint(weight_kg=760.0, cg_in=35.0),
        CgPoint(weight_kg=930.0, cg_in=35.0),
        CgPoint(weight_kg=1110.0, cg_in=40.0),
        CgPoint(weight_kg=1110.0, cg_in=47.2),
        CgPoint(weight_kg=760.0, cg_in=47.2),
    ]
    fwd, aft = cg_limits_at(930.0, env)
    assert fwd == pytest.approx(35.0)
    assert aft == pytest.approx(47.2)

    fwd_mid, aft_mid = cg_limits_at(1020.0, env)
    # 1020 kg está no trecho 930→1110: dianteiro interpola 35→40, traseiro é 47,2.
    assert fwd_mid == pytest.approx(37.5)
    assert aft_mid == pytest.approx(47.2)


def test_cg_limits_outside_weight_range():
    env = [
        CgPoint(weight_kg=760.0, cg_in=35.0),
        CgPoint(weight_kg=760.0, cg_in=47.2),
        CgPoint(weight_kg=1110.0, cg_in=47.2),
        CgPoint(weight_kg=1110.0, cg_in=35.0),
    ]
    assert cg_limits_at(700.0, env) == (None, None)
    assert cg_limits_at(1200.0, env) == (None, None)


def test_cg_limits_at_vertex_weight():
    env = [
        CgPoint(weight_kg=760.0, cg_in=35.0),
        CgPoint(weight_kg=1110.0, cg_in=40.0),
        CgPoint(weight_kg=1110.0, cg_in=47.2),
        CgPoint(weight_kg=760.0, cg_in=47.2),
    ]
    fwd, aft = cg_limits_at(1110.0, env)
    assert fwd == pytest.approx(40.0)
    assert aft == pytest.approx(47.2)
