from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class FuelProfile(BaseModel):
    """Consumo por fase (L/h) e parametros de trecho do modelo de aeronave."""

    taxi_lph: float = Field(gt=0)
    climb_lph: float = Field(gt=0)
    cruise_lph: float = Field(gt=0)
    descent_lph: float = Field(gt=0)
    holding_lph: float | None = None  # default: cruise_lph

    cruise_tas_kt: float = Field(gt=0)
    climb_time_min: float = Field(ge=0)
    climb_distance_nm: float = Field(ge=0)
    descent_time_min: float = Field(ge=0)
    descent_distance_nm: float = Field(ge=0)
    taxi_time_min: float = Field(default=8, ge=0)

    fuel_density_kg_per_l: float = Field(default=0.71, gt=0)

    @model_validator(mode="after")
    def _defaults(self) -> "FuelProfile":
        if self.holding_lph is None:
            self.holding_lph = self.cruise_lph
        return self


class WeightLimits(BaseModel):
    empty_kg: float = Field(gt=0)
    mtow_kg: float = Field(gt=0)
    mlw_kg: float = Field(gt=0)
    mzfw_kg: float = Field(gt=0)
    fuel_capacity_l: float = Field(gt=0)

    @model_validator(mode="after")
    def _check_limits(self) -> "WeightLimits":
        if self.empty_kg >= self.mtow_kg:
            raise ValueError("peso vazio deve ser menor que MTOW")
        if self.mlw_kg > self.mtow_kg:
            raise ValueError("MLW nao pode exceder MTOW")
        if self.mzfw_kg > self.mtow_kg:
            raise ValueError("MZFW nao pode exceder MTOW")
        if self.mzfw_kg <= self.empty_kg:
            raise ValueError("MZFW deve ser maior que o peso vazio")
        return self


class Aircraft(BaseModel):
    """Cadastro de aeronave por matricula."""

    registration: str = Field(min_length=3, max_length=8)
    model: str
    engine_type: Literal["piston", "turboprop", "jet"] = "piston"
    category: Literal["A", "B", "C", "D"] = "A"

    # Velocidades (kt)
    vs_kt: float = Field(gt=0)
    vx_kt: float | None = None
    vy_kt: float | None = None
    vref_kt: float | None = None
    v1_kt: float | None = None
    vr_kt: float | None = None
    v2_kt: float | None = None
    vyse_kt: float | None = None

    # Tetos e subida
    service_ceiling_ft: float | None = None
    single_engine_ceiling_ft: float | None = None
    climb_rate_fpm: float | None = None

    fuel: FuelProfile
    weights: WeightLimits

    # Balanceamento: braços por estação (pol. ou m, conforme origem do dado)
    arms: dict[str, float] = Field(default_factory=dict)
    cg_envelope: list[dict[str, float]] = Field(default_factory=list)

    equipment: list[str] = Field(default_factory=list)

    # ACN (Aircraft Classification Number) — obrigatorio para MTOW > 5700 kg (ICAO Annex 14).
    # Para aeronaves <= 5700 kg a verificacao PCN/ACN nao e exigida pela norma.
    # Fonte: AFM/POH do modelo. None = nao cadastrado.
    acn: float | None = None

    @model_validator(mode="after")
    def _check_speeds(self) -> "Aircraft":
        if self.vy_kt is not None and self.vy_kt <= self.vs_kt:
            raise ValueError("Vy deve ser maior que Vs")
        return self
