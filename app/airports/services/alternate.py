from __future__ import annotations

"""AlternateFinder: sugere alternativa IFR por raio e elegibilidade."""

import math
from dataclasses import dataclass

from airports.models.airport import Airport
from airports.services.runway import RunwayChecker
from airports.storage.repo import AirportRepository
from dispatch.models.aircraft import Aircraft

# Raio de busca por tipo de motor (NM)
_RADIUS_NM: dict[str, float] = {
    "piston": 100.0,
    "turboprop": 200.0,
    "jet": 200.0,
}


def _haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distância haversine em NM."""
    r_nm = 3440.065
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return 2 * r_nm * math.asin(math.sqrt(a))


@dataclass
class AlternateCandidate:
    airport: Airport
    distance_nm: float
    iap_match: list[str]    # procedimentos compatíveis com o equipamento da aeronave
    runway_ok: bool


class AlternateFinder:
    """Busca alternativas IFR a partir de um aeródromo de destino."""

    def __init__(self, repo: AirportRepository) -> None:
        self.repo = repo

    def find(
        self,
        destination_icao: str,
        aircraft: Aircraft,
        landing_weight_kg: float | None = None,
        max_results: int = 5,
    ) -> list[AlternateCandidate]:
        """Retorna alternativas elegíveis ordenadas por distância crescente.

        Critérios de elegibilidade:
          - Tem IAP compatível com os equipamentos da aeronave
          - Pista não-impeditiva no peso previsto de pouso
          - Não é o aeródromo de destino
          - Dentro do raio por tipo de motor
        """
        try:
            dest = self.repo.get(destination_icao)
        except Exception:
            return []

        radius_nm = _RADIUS_NM.get(aircraft.engine_type, 100.0)
        checker = RunwayChecker(aircraft, landing_weight_kg)
        equip_upper = {e.upper() for e in aircraft.equipment}

        candidates: list[AlternateCandidate] = []

        for airport in self.repo.list_all():
            if airport.icao == dest.icao:
                continue

            dist = _haversine_nm(dest.lat, dest.lon, airport.lat, airport.lon)
            if dist > radius_nm:
                continue

            # Precisa de pelo menos um IAP e equipamento compatível
            iap_match = [
                proc for proc in airport.iap_available
                if proc.upper() in equip_upper
                or proc.upper() == "RNP" and "GNSS" in equip_upper
            ]
            if not iap_match:
                continue

            # Checagem de pista (qualquer pista OK é suficiente)
            runway_ok = any(
                not checker.check(airport.icao, rwy).overall.value == "IMPERATIVE"
                for rwy in airport.runways
            ) if airport.runways else False

            candidates.append(AlternateCandidate(
                airport=airport,
                distance_nm=round(dist, 1),
                iap_match=iap_match,
                runway_ok=runway_ok,
            ))

        # Elegíveis primeiro (runway OK), depois por distância
        candidates.sort(key=lambda c: (not c.runway_ok, c.distance_nm))
        return candidates[:max_results]

    def suggest(
        self,
        destination_icao: str,
        aircraft: Aircraft,
        landing_weight_kg: float | None = None,
    ) -> AlternateCandidate | None:
        """Retorna a melhor alternativa (primeira da lista) ou None."""
        results = self.find(destination_icao, aircraft, landing_weight_kg, max_results=1)
        return results[0] if results else None
