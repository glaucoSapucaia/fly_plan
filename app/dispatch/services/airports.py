from __future__ import annotations

"""Facade de aeródromos para o módulo dispatch.

Delega ao AirportRepository do módulo airports (Módulo 2).
Mantém a assinatura original `airport_position()` para não quebrar o FuelPlanner.
"""

from airports.models.airport import Airport
from airports.storage.repo import AirportRepository, UnknownAirport

__all__ = ["Airport", "UnknownAirport", "airport_position", "get_repo"]

_repo: AirportRepository | None = None


def get_repo() -> AirportRepository:
    global _repo
    if _repo is None:
        _repo = AirportRepository()
    return _repo


def airport_position(icao: str) -> Airport:
    """Retorna dados do aeródromo pelo código ICAO."""
    return get_repo().get(icao)
