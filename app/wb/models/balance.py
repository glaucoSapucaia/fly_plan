"""Modelos de dados do balanceamento (cheque 1 da matriz GO/NO-GO)."""
from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class LoadStation(BaseModel):
    """Uma estação de carga efetivamente usada no voo."""

    label: str                     # ex.: "Aeronave vazia", "Pax traseiros (2)"
    weight_kg: float
    arm_in: float                  # braço em polegadas (datum do fabricante)

    @property
    def moment_kg_in(self) -> float:
        return self.weight_kg * self.arm_in


class CgPoint(BaseModel):
    """Vértice do polígono do envelope: peso (kg) × CG (pol)."""

    weight_kg: float
    cg_in: float

    @model_validator(mode="after")
    def _positive(self) -> "CgPoint":
        if self.weight_kg <= 0:
            raise ValueError("peso do vértice do envelope deve ser positivo")
        return self


class BalanceStatus(str, Enum):
    OK = "OK"
    OUT_FWD = "FORA_DIANTEIRO"
    OUT_AFT = "FORA_TRASEIRO"
    NO_ENVELOPE = "SEM_ENVELOPE"


class PhaseCg(BaseModel):
    """CG de uma fase do voo contra o envelope."""

    phase: Literal["ZFW", "TOW", "LW"]
    weight_kg: float
    cg_in: float | None = None
    fwd_limit_in: float | None = None     # limite dianteiro no peso em questão
    aft_limit_in: float | None = None     # limite traseiro no peso em questão
    inside: bool | None = None
    message: str = ""


class BalanceResult(BaseModel):
    """Resultado completo do cheque de peso e balanceamento."""

    status: BalanceStatus
    stations: list[LoadStation] = Field(default_factory=list)
    phases: list[PhaseCg] = Field(default_factory=list)
    zfw_kg: float | None = None
    tow_kg: float | None = None
    lw_kg: float | None = None
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)

    @property
    def ok(self) -> bool:
        """Cheque completo aprovado: envelope e limites de peso."""
        return self.status == BalanceStatus.OK and not self.reasons

    def phase(self, name: str) -> PhaseCg | None:
        return next((p for p in self.phases if p.phase == name), None)

    @property
    def cg_zfw_in(self) -> float | None:
        p = self.phase("ZFW")
        return p.cg_in if p else None

    @property
    def cg_tow_in(self) -> float | None:
        p = self.phase("TOW")
        return p.cg_in if p else None

    @property
    def cg_lw_in(self) -> float | None:
        p = self.phase("LW")
        return p.cg_in if p else None
