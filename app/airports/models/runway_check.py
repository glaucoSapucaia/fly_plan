from __future__ import annotations

"""Modelos de resultado da checagem de pista."""

from enum import Enum
from typing import Literal

from pydantic import BaseModel


class CheckStatus(str, Enum):
    OK = "OK"
    CAUTION = "CAUTION"       # margem < 10%
    IMPERATIVE = "IMPERATIVE"  # abaixo do mínimo
    SKIPPED = "SKIPPED"        # dado ausente, checagem não aplicável


class RunwayItemResult(BaseModel):
    """Resultado de um item individual da checagem."""

    item: Literal["length", "pcn", "width"]
    status: CheckStatus
    actual: float | None = None      # valor medido / disponível
    required: float | None = None    # valor mínimo requerido
    margin_pct: float | None = None  # margem percentual (apenas para OK/CAUTION)
    note: str = ""


class RunwayCheckResult(BaseModel):
    """Resultado completo da checagem de uma pista para uma aeronave."""

    airport_icao: str
    runway_designator: str
    aircraft_registration: str
    condition: Literal["dry", "wet", "grass"] = "dry"

    items: list[RunwayItemResult]

    @property
    def overall(self) -> CheckStatus:
        """Status mais restritivo entre os itens verificados (ignora SKIPPED)."""
        active = [i for i in self.items if i.status != CheckStatus.SKIPPED]
        if not active:
            return CheckStatus.SKIPPED
        priority = {
            CheckStatus.IMPERATIVE: 0,
            CheckStatus.CAUTION: 1,
            CheckStatus.OK: 2,
        }
        return min(active, key=lambda i: priority[i.status]).status

    @property
    def is_ok(self) -> bool:
        return self.overall in (CheckStatus.OK, CheckStatus.SKIPPED)
