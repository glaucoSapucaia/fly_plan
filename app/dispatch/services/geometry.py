from __future__ import annotations

import math

_EARTH_RADIUS_NM = 3440.065  # raio medio da Terra em milhas nauticas


def great_circle_nm(
    lat1: float, lon1: float, lat2: float, lon2: float
) -> float:
    """Distancia great-circle (haversine) entre dois pontos, em NM.

    Coordenadas em graus decimais.
    """
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
    )
    return 2 * _EARTH_RADIUS_NM * math.asin(math.sqrt(a))
