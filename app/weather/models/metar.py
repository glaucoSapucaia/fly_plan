"""Modelos de dados para METAR/SPECI parseado."""
from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field


class RunwayConditionGroup(BaseModel):
    """Grupo R do METAR (RWYCC/condição de pista)."""

    runway: str                     # ex: "28", "10L"
    condition: Literal["dry", "wet", "grass", "contaminated"] = "dry"
    rwycc: int | None = None        # 0-6; 6=dry, 5=wet
    raw: str = ""                   # string bruta do grupo


class ParsedMetar(BaseModel):
    """METAR/SPECI decodificado."""

    station: str                    # ICAO 4 letras
    time_utc: dt.datetime | None = None
    wind_dir_deg: int | None = None     # None = VRB
    wind_speed_kt: int = 0
    wind_gust_kt: int | None = None
    wind_variable: bool = False
    vis_m: int | None = None            # None = CAVOK
    cavok: bool = False
    ceiling_ft: int | None = None       # teto BKN/OVC mais baixo; None = sem teto
    weather: list[str] = Field(default_factory=list)  # ex: ["TS", "RA", "-RA"]
    temp_c: float | None = None
    dewpoint_c: float | None = None
    altimeter_hpa: float | None = None
    runway_conditions: list[RunwayConditionGroup] = Field(default_factory=list)
    raw: str = ""                   # string original
    is_prototype: bool = True       # True = dado hard-coded, não da API

    @property
    def has_ts(self) -> bool:
        """Há trovoada presente (TS ou TSRA etc.)."""
        return any("TS" in w for w in self.weather)

    @property
    def has_cb(self) -> bool:
        """Há cumulonimbus reportado."""
        return any("CB" in w for w in self.weather)

    @property
    def vis_ok_for_vfr(self) -> bool:
        """Visibilidade >= 5000 m (conservador, ajustado pelo VfrChecker por classe)."""
        if self.cavok:
            return True
        return (self.vis_m or 0) >= 5000
