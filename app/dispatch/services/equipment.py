from __future__ import annotations

from dispatch.models.aircraft import Aircraft

# Equipamento base exigido para despachar IFR na Fase 1. Sensores especificos
# de procedimento (Baro-VNAV, DME etc.) entram no cruzamento de minimos do
# modulo de meteo/procedimentos, nao aqui.
IFR_BASE_EQUIPMENT = ("GNSS", "VOR")


def _normalize(items: list[str]) -> set[str]:
    return {item.strip().upper() for item in items if item and item.strip()}


def missing_for_ifr(aircraft: Aircraft) -> list[str]:
    """Itens de equipamento base que faltam para despachar IFR.

    Comparacao case-insensitive e ignora espacos; retorna na ordem da lista
    base para exibir motivo claro ao piloto.
    """
    installed = _normalize(aircraft.equipment)
    return [item for item in IFR_BASE_EQUIPMENT if item not in installed]
