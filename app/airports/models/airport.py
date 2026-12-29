from __future__ import annotations

"""Modelos de dados de aeródromos (ROTAER/AIP Brasil)."""

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field


class Runway(BaseModel):
    """Dados de uma pista de um aeródromo."""

    designator: str  # ex: "10/28", "18L/36R"

    # Distâncias declaradas (metros)
    lda_m: float = Field(gt=0, description="Landing Distance Available")
    toda_m: float | None = None   # Take-Off Distance Available
    asda_m: float | None = None   # Accelerate-Stop Distance Available
    width_m: float = Field(gt=0, description="Largura da pista (m)")

    # Pavimento
    pcn: int | None = None        # Pavement Classification Number (legado ACN/PCN)
    # pcr será suportado em P6 — durante a transição, mantemos pcn como campo principal
    surface: Literal["ASPH", "CONC", "GRASS", "DIRT", "OTHER"] = "ASPH"


class Airport(BaseModel):
    """Dados de aeródromo conforme ROTAER/AIP Brasil."""

    icao: str = Field(min_length=4, max_length=4)
    name: str
    city: str
    uf: str = Field(min_length=2, max_length=2)

    lat: float   # decimal, negativo = Sul
    lon: float   # decimal, negativo = Oeste
    elevation_ft: float = 0.0

    runways: list[Runway] = Field(default_factory=list)

    # Procedimentos de aproximação disponíveis
    iap_available: list[str] = Field(
        default_factory=list,
        description="Lista de procedimentos: ILS, RNP, VOR, NDB, etc.",
    )

    has_fuel: bool = False
    has_lighting: bool = False          # balizamento noturno
    operating_hours: str = ""           # string ROTAER, ex: "HJ" ou "1000-2200"
    services: list[str] = Field(default_factory=list)

    # Classe do espaço aéreo: C = controlado especial, D = controlado, G = não controlado
    airspace_class: str = "G"

    # Metadados do ciclo
    airac_cycle: str = ""               # ex: "2613"
    airac_effective_date: str = ""      # ISO date string, ex: "2026-11-27"


class AirportDatabase(BaseModel):
    """Envelope do arquivo rotaer_<CICLO>.json."""

    airac_cycle: str
    airac_effective_date: str           # ISO date string
    airac_expiry_date: str              # ISO date string (effective + 28 dias)
    airports: list[Airport]

    def expiry(self) -> dt.date:
        return dt.date.fromisoformat(self.airac_expiry_date)

    def is_current(self) -> bool:
        return dt.date.today() <= self.expiry()
