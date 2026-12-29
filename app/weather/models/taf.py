"""Modelos de dados para TAF parseado."""
from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field


class TafGroup(BaseModel):
    """Um período do TAF (FM, TEMPO, BECMG, PROB30/40 ou base)."""

    group_type: Literal["BASE", "FM", "TEMPO", "BECMG", "PROB30", "PROB40"] = "BASE"
    valid_from: dt.datetime | None = None
    valid_to: dt.datetime | None = None
    wind_dir_deg: int | None = None
    wind_speed_kt: int = 0
    wind_gust_kt: int | None = None
    wind_variable: bool = False
    vis_m: int | None = None
    cavok: bool = False
    ceiling_ft: int | None = None
    weather: list[str] = Field(default_factory=list)

    def overlaps(self, window_from: dt.datetime, window_to: dt.datetime) -> bool:
        """Verifica se o grupo se sobrepõe à janela [window_from, window_to]."""
        if self.valid_from is None or self.valid_to is None:
            return True  # grupo BASE sem delimitação cobre tudo
        return self.valid_from < window_to and self.valid_to > window_from


class ParsedTaf(BaseModel):
    """TAF decodificado."""

    station: str
    issued_utc: dt.datetime | None = None
    valid_from: dt.datetime | None = None
    valid_to: dt.datetime | None = None
    groups: list[TafGroup] = Field(default_factory=list)
    raw: str = ""
    is_prototype: bool = True

    def groups_for_window(
        self, window_from: dt.datetime, window_to: dt.datetime
    ) -> list[TafGroup]:
        """Retorna grupos que se sobrepõem à janela de interesse."""
        return [g for g in self.groups if g.overlaps(window_from, window_to)]

    def worst_ceiling_ft(self, window_from: dt.datetime, window_to: dt.datetime) -> int | None:
        """Pior teto (mais baixo) na janela. None = sem teto declarado (claro)."""
        relevant = self.groups_for_window(window_from, window_to)
        ceilings = [g.ceiling_ft for g in relevant if g.ceiling_ft is not None]
        return min(ceilings) if ceilings else None

    def worst_vis_m(self, window_from: dt.datetime, window_to: dt.datetime) -> int | None:
        """Pior visibilidade na janela."""
        relevant = self.groups_for_window(window_from, window_to)
        cavok_groups = [g for g in relevant if g.cavok]
        if cavok_groups and len(cavok_groups) == len(relevant):
            return 9999
        vis_values = [g.vis_m for g in relevant if g.vis_m is not None and not g.cavok]
        return min(vis_values) if vis_values else None

    def has_ts_in_window(self, window_from: dt.datetime, window_to: dt.datetime) -> bool:
        """Há trovoada em algum grupo da janela."""
        relevant = self.groups_for_window(window_from, window_to)
        return any(any("TS" in w for w in g.weather) for g in relevant)

    def has_prob30_ts(self, window_from: dt.datetime, window_to: dt.datetime) -> bool:
        """Há PROB30 com TS na janela."""
        relevant = self.groups_for_window(window_from, window_to)
        return any(
            g.group_type == "PROB30" and any("TS" in w for w in g.weather)
            for g in relevant
        )
