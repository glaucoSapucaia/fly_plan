from __future__ import annotations

from dataclasses import dataclass

FUEL_TOLERANCE_PCT = 10.0
EET_TOLERANCE_MIN = 5.0


@dataclass(frozen=True)
class CalibrationResult:
    """Comparacao entre o despacho planejado e o voo real observado."""

    planned_block_l: float
    observed_block_l: float
    planned_eet_min: float
    observed_eet_min: float

    @property
    def fuel_delta_l(self) -> float:
        return round(self.planned_block_l - self.observed_block_l, 2)

    @property
    def fuel_delta_pct(self) -> float:
        if self.observed_block_l == 0:
            return float("inf")
        return round(
            (self.planned_block_l - self.observed_block_l)
            / self.observed_block_l
            * 100,
            1,
        )

    @property
    def eet_delta_min(self) -> float:
        return round(self.planned_eet_min - self.observed_eet_min, 1)

    @property
    def within_tolerance(self) -> bool:
        return (
            abs(self.fuel_delta_pct) <= FUEL_TOLERANCE_PCT
            and abs(self.eet_delta_min) <= EET_TOLERANCE_MIN
        )


def calibrate(
    planned_block_l: float,
    planned_eet_min: float,
    observed_block_l: float,
    observed_eet_min: float,
) -> CalibrationResult:
    return CalibrationResult(
        planned_block_l=planned_block_l,
        observed_block_l=observed_block_l,
        planned_eet_min=planned_eet_min,
        observed_eet_min=observed_eet_min,
    )
