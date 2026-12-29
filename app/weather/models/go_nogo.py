"""Modelos de resultado GO/NO-GO VFR e viabilidade de aproximação IFR."""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class GoNoGoStatus(str, Enum):
    GO = "GO"
    CAUTION = "ATENÇÃO"
    NO_GO = "NO-GO"


class ApproachStatus(str, Enum):
    OPERABLE = "OPERÁVEL"
    MARGINAL = "MARGEM MENOR"
    NOT_RECOMMENDED = "NÃO RECOMENDADO"
    BELOW_MINIMUMS = "ABAIXO DOS MÍNIMOS"
    NO_DATA = "SEM DADOS"


class GoNoGoResult(BaseModel):
    """Resultado da análise GO/NO-GO VFR."""

    status: GoNoGoStatus
    ceiling_ft: int | None = None
    vis_m: int | None = None
    min_ceiling_ft: int | None = None
    min_vis_m: int | None = None
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    airspace_class: str = "D"
    is_prototype: bool = True


class ApproachResult(BaseModel):
    """Resultado da análise de viabilidade de um procedimento de aproximação IFR."""

    procedure: str              # ex: "ILS17R", "RNP28"
    status: ApproachStatus
    ceiling_ft: int | None = None       # teto previsto (TAF)
    vis_m: int | None = None            # vis prevista (TAF)
    min_ceiling_ft: int | None = None   # DA/H do procedimento
    min_vis_m: int | None = None        # vis mínima do procedimento
    margin_ceiling_pct: float | None = None
    margin_vis_pct: float | None = None
    note: str = ""
