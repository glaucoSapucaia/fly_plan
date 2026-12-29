"""Geometria do envelope de CG (polígono peso × CG)."""
from __future__ import annotations

from wb.models.balance import CgPoint


def point_in_polygon(x: float, y: float, vertices: list[tuple[float, float]]) -> bool:
    """Ray casting clássico; `vertices` fecha o polígono implicitamente."""
    inside = False
    n = len(vertices)
    for i in range(n):
        x1, y1 = vertices[i]
        x2, y2 = vertices[(i + 1) % n]
        crosses = (y1 > y) != (y2 > y)
        if crosses:
            x_at = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < x_at:
                inside = not inside
    return inside


def cg_limits_at(weight: float, envelope: list[CgPoint]) -> tuple[float | None, float | None]:
    """Limites dianteiro/traseiro de CG na horizontal `weight`.

    Intersecta o polígono com a reta peso=weight e devolve (cg_mínimo,
    cg_máximo). Pesos fora da faixa coberta pelo envelope devolvem
    (None, None).
    """
    if len(envelope) < 3:
        return (None, None)

    crossings: list[float] = []
    n = len(envelope)
    for i in range(n):
        a = envelope[i]
        b = envelope[(i + 1) % n]
        w1, w2 = a.weight_kg, b.weight_kg
        if w1 == w2:
            if w1 == weight:
                crossings.extend((a.cg_in, b.cg_in))
            continue
        lo, hi = (w1, w2) if w1 < w2 else (w2, w1)
        if lo <= weight <= hi:
            t = (weight - w1) / (w2 - w1)
            crossings.append(a.cg_in + t * (b.cg_in - a.cg_in))
    # Vértices exatamente no peso consultado também delimitam
    for vertex in envelope:
        if vertex.weight_kg == weight:
            crossings.append(vertex.cg_in)

    if not crossings:
        return (None, None)
    return (min(crossings), max(crossings))
