from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field, field_validator

FlightRules = Literal["vfr", "ifr"]
DayPeriod = Literal["day", "night"]


class Flight(BaseModel):
    """Entrada do piloto para o planejamento do voo."""

    registration: str = Field(min_length=4, max_length=8)
    origin: str = Field(min_length=4, max_length=4)
    destination: str = Field(min_length=4, max_length=4)
    alternate: str | None = Field(default=None, min_length=4, max_length=4)

    eobt: dt.datetime  # UTC
    rules: FlightRules = "vfr"
    period: DayPeriod = "day"

    pilot_kg: float = Field(gt=0)
    pax_kg: list[float] = Field(default_factory=list)
    baggage_kg: float = Field(default=0, ge=0)
    extra_fuel_l: float = Field(default=0, ge=0)

    @field_validator("origin", "destination", "alternate")
    @classmethod
    def _icao(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        if not cleaned.isalpha() or len(cleaned) != 4:
            raise ValueError("codigo ICAO deve ter exatamente 4 letras")
        return cleaned

    @field_validator("pax_kg")
    @classmethod
    def _pax(cls, value: list[float]) -> list[float]:
        for weight in value:
            if weight <= 0:
                raise ValueError("peso de passageiro deve ser positivo")
        return value

    @property
    def pax_count(self) -> int:
        return len(self.pax_kg)

    @property
    def pax_total_kg(self) -> float:
        return sum(self.pax_kg)
