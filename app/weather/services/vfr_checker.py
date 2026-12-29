"""Verificador GO/NO-GO VFR por classe de espaço aéreo e turno (RBAC 91)."""
from __future__ import annotations

import datetime as dt
from typing import Literal

from weather.models.metar import ParsedMetar
from weather.models.taf import ParsedTaf
from weather.models.go_nogo import GoNoGoResult, GoNoGoStatus


# Mínimos VFR RBAC 91.155/91.157 por classe e turno
# (ceiling_ft, vis_m) — None em ceiling = sem mínimo de teto declarado
VFR_MINIMUMS: dict[str, dict[str, tuple[int | None, int]]] = {
    "C": {"day": (1500, 5000), "night": (1500, 8000)},
    "D": {"day": (1500, 5000), "night": (1500, 8000)},
    # Classe G acima de 3000 ft AGL
    "G_high": {"day": (1000, 5000), "night": (1500, 8000)},
    # Classe G até 3000 ft AGL e TAS <= 140 kt
    "G_low": {"day": (None, 1500), "night": (1500, 8000)},
}

# Fallback para classes não mapeadas
_DEFAULT_CLASS = "D"


def _get_minimums(airspace_class: str, period: str) -> tuple[int | None, int]:
    """Retorna (min_ceiling_ft, min_vis_m) para classe e turno."""
    key = airspace_class if airspace_class in VFR_MINIMUMS else _DEFAULT_CLASS
    return VFR_MINIMUMS[key][period]


def _margin_pct(value: int, minimum: int) -> float:
    """Calcula margem percentual: (value - minimum) / minimum * 100."""
    if minimum == 0:
        return 100.0
    return (value - minimum) / minimum * 100.0


class VfrChecker:
    """Avalia condições VFR contra mínimos do RBAC 91."""

    def check_metar(
        self,
        metar: ParsedMetar,
        period: Literal["day", "night"],
        airspace_class: str = "D",
    ) -> GoNoGoResult:
        """Avalia o METAR atual e retorna GO/CAUTION/NO-GO."""
        min_ceiling, min_vis = _get_minimums(airspace_class, period)
        reasons: list[str] = []
        warnings: list[str] = []

        # CAVOK → GO imediato
        if metar.cavok:
            return GoNoGoResult(
                status=GoNoGoStatus.GO,
                ceiling_ft=None,
                vis_m=None,
                min_ceiling_ft=min_ceiling,
                min_vis_m=min_vis,
                reasons=[],
                warnings=[],
                airspace_class=airspace_class,
                is_prototype=metar.is_prototype,
            )

        # CB/TS na área → NO-GO
        if metar.has_ts:
            reasons.append("CB/TS na área")
            return GoNoGoResult(
                status=GoNoGoStatus.NO_GO,
                ceiling_ft=metar.ceiling_ft,
                vis_m=metar.vis_m,
                min_ceiling_ft=min_ceiling,
                min_vis_m=min_vis,
                reasons=reasons,
                warnings=warnings,
                airspace_class=airspace_class,
                is_prototype=metar.is_prototype,
            )

        no_go = False

        # Verificar teto
        ceiling_ft = metar.ceiling_ft
        if min_ceiling is not None and ceiling_ft is not None:
            if ceiling_ft < min_ceiling:
                reasons.append(
                    f"teto abaixo do mínimo ({ceiling_ft} ft < {min_ceiling} ft)"
                )
                no_go = True
            elif ceiling_ft < min_ceiling * 1.20:
                warnings.append(
                    f"teto próximo ao mínimo ({ceiling_ft} ft, mínimo {min_ceiling} ft)"
                )

        # Verificar visibilidade
        vis_m = metar.vis_m
        if vis_m is not None:
            if vis_m < min_vis:
                reasons.append(
                    f"visibilidade abaixo do mínimo ({vis_m} m < {min_vis} m)"
                )
                no_go = True
            elif vis_m < min_vis * 1.20:
                warnings.append(
                    f"visibilidade próxima ao mínimo ({vis_m} m, mínimo {min_vis} m)"
                )

        if no_go:
            status = GoNoGoStatus.NO_GO
        elif warnings:
            status = GoNoGoStatus.CAUTION
        else:
            status = GoNoGoStatus.GO

        return GoNoGoResult(
            status=status,
            ceiling_ft=ceiling_ft,
            vis_m=vis_m,
            min_ceiling_ft=min_ceiling,
            min_vis_m=min_vis,
            reasons=reasons,
            warnings=warnings,
            airspace_class=airspace_class,
            is_prototype=metar.is_prototype,
        )

    def check_taf(
        self,
        taf: ParsedTaf,
        window_from: dt.datetime,
        window_to: dt.datetime,
        period: Literal["day", "night"],
        airspace_class: str = "D",
    ) -> GoNoGoResult:
        """Avalia a janela do TAF e retorna GO/CAUTION/NO-GO."""
        min_ceiling, min_vis = _get_minimums(airspace_class, period)
        reasons: list[str] = []
        warnings: list[str] = []

        worst_ceiling = taf.worst_ceiling_ft(window_from, window_to)
        worst_vis = taf.worst_vis_m(window_from, window_to)
        has_ts = taf.has_ts_in_window(window_from, window_to)
        has_prob30_ts = taf.has_prob30_ts(window_from, window_to)

        # TS confirmado → NO-GO
        if has_ts:
            reasons.append("CB/TS previsto na janela")
            return GoNoGoResult(
                status=GoNoGoStatus.NO_GO,
                ceiling_ft=worst_ceiling,
                vis_m=worst_vis,
                min_ceiling_ft=min_ceiling,
                min_vis_m=min_vis,
                reasons=reasons,
                warnings=warnings,
                airspace_class=airspace_class,
                is_prototype=taf.is_prototype,
            )

        no_go = False

        # Teto pior da janela
        if min_ceiling is not None and worst_ceiling is not None:
            if worst_ceiling < min_ceiling:
                reasons.append(
                    f"teto previsto abaixo do mínimo ({worst_ceiling} ft < {min_ceiling} ft)"
                )
                no_go = True
            elif worst_ceiling < min_ceiling * 1.20:
                warnings.append(
                    f"teto previsto próximo ao mínimo ({worst_ceiling} ft, mínimo {min_ceiling} ft)"
                )

        # Visibilidade pior da janela
        if worst_vis is not None:
            if worst_vis < min_vis:
                reasons.append(
                    f"visibilidade prevista abaixo do mínimo ({worst_vis} m < {min_vis} m)"
                )
                no_go = True
            elif worst_vis < min_vis * 1.20:
                warnings.append(
                    f"visibilidade prevista próxima ao mínimo ({worst_vis} m, mínimo {min_vis} m)"
                )

        # PROB30 TS → CAUTION mesmo com condições GO
        if has_prob30_ts and not no_go:
            warnings.append("PROB30 TS na janela — verificar evolução meteorológica")

        if no_go:
            status = GoNoGoStatus.NO_GO
        elif warnings:
            status = GoNoGoStatus.CAUTION
        else:
            status = GoNoGoStatus.GO

        return GoNoGoResult(
            status=status,
            ceiling_ft=worst_ceiling,
            vis_m=worst_vis,
            min_ceiling_ft=min_ceiling,
            min_vis_m=min_vis,
            reasons=reasons,
            warnings=warnings,
            airspace_class=airspace_class,
            is_prototype=taf.is_prototype,
        )
