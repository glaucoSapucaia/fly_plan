"""Verificador de viabilidade de aproximação IFR por procedimento."""
from __future__ import annotations

import datetime as dt

from weather.models.taf import ParsedTaf
from weather.models.go_nogo import ApproachResult, ApproachStatus


class IfrChecker:
    """Avalia a viabilidade de procedimentos de aproximação IFR com base no TAF."""

    def __init__(self, iap_minima: dict) -> None:
        """
        Recebe o dict de mínimos IAP carregado do iap_minima.json.

        Estrutura esperada::

            {
              "SBSP": {
                "ILS17R": {
                  "A": {"da_ft": 200, "vis_m": 550},
                  "B": {"da_ft": 200, "vis_m": 550},
                  ...
                },
                ...
              },
              ...
            }
        """
        self._minima = iap_minima

    # ------------------------------------------------------------------

    def check(
        self,
        icao: str,
        taf: ParsedTaf,
        eta_window_from: dt.datetime,
        eta_window_to: dt.datetime,
        aircraft_category: str = "A",
    ) -> list[ApproachResult]:
        """
        Avalia todos os procedimentos disponíveis para o aeródromo.

        A janela de avaliação do TAF é ``[eta_window_from, eta_window_to]``
        (tipicamente ETA ± 1 h, fornecida pelo chamador).

        Retorna uma lista de :class:`ApproachResult`, um por procedimento.
        """
        airport_data = self._minima.get(icao.upper())
        if not airport_data:
            return [
                ApproachResult(
                    procedure=icao,
                    status=ApproachStatus.NO_DATA,
                    note=f"Aeródromo {icao} não encontrado na tabela de mínimos IAP.",
                )
            ]

        # Pior teto e vis TAF na janela
        worst_ceiling = taf.worst_ceiling_ft(eta_window_from, eta_window_to)
        worst_vis = taf.worst_vis_m(eta_window_from, eta_window_to)
        has_ts = taf.has_ts_in_window(eta_window_from, eta_window_to)

        # Verificar se há grupos TEMPO/PROB abaixo dos mínimos na janela
        relevant_groups = taf.groups_for_window(eta_window_from, eta_window_to)
        degraded_groups = [
            g for g in relevant_groups
            if g.group_type in ("TEMPO", "PROB30", "PROB40")
        ]

        results: list[ApproachResult] = []

        for procedure, cat_data in airport_data.items():
            category = aircraft_category.upper()
            if category not in cat_data:
                # Fallback para cat A se não disponível
                category = "A" if "A" in cat_data else next(iter(cat_data))
            minima = cat_data[category]
            da_ft: int = minima["da_ft"]
            min_vis_m: int = minima["vis_m"]

            if worst_ceiling is None and worst_vis is None:
                # TAF sem dados de teto/vis — sem dados suficientes
                results.append(
                    ApproachResult(
                        procedure=procedure,
                        status=ApproachStatus.NO_DATA,
                        min_ceiling_ft=da_ft,
                        min_vis_m=min_vis_m,
                        note="TAF sem dados de teto/vis na janela.",
                    )
                )
                continue

            # Usar valores disponíveis; None → assume condições favoráveis (conservador não)
            ceiling_ft = worst_ceiling
            vis_m = worst_vis

            # Calcular margens
            margin_ceiling_pct: float | None = None
            margin_vis_pct: float | None = None

            if ceiling_ft is not None:
                margin_ceiling_pct = (ceiling_ft - da_ft) / da_ft * 100.0 if da_ft > 0 else None
            if vis_m is not None:
                margin_vis_pct = (vis_m - min_vis_m) / min_vis_m * 100.0 if min_vis_m > 0 else None

            # Verificar se grupos TEMPO/PROB ficam abaixo dos mínimos
            prob_below = False
            for g in degraded_groups:
                g_ceiling = g.ceiling_ft
                g_vis = g.vis_m
                if g_ceiling is not None and g_ceiling < da_ft:
                    prob_below = True
                    break
                if g_vis is not None and g_vis < min_vis_m:
                    prob_below = True
                    break

            # Determinar status
            below_ceiling = ceiling_ft is not None and ceiling_ft < da_ft
            below_vis = vis_m is not None and vis_m < min_vis_m

            if below_ceiling or below_vis or has_ts:
                status = ApproachStatus.BELOW_MINIMUMS
                note_parts: list[str] = []
                if below_ceiling:
                    note_parts.append(f"teto {ceiling_ft} ft < DA/H {da_ft} ft")
                if below_vis:
                    note_parts.append(f"vis {vis_m} m < mín {min_vis_m} m")
                if has_ts:
                    note_parts.append("TS na janela")
                note = "; ".join(note_parts)
            elif prob_below:
                status = ApproachStatus.NOT_RECOMMENDED
                note = "Grupos TEMPO/PROB abaixo dos mínimos na janela"
            else:
                # Teto ≥ DA + 200 ft e vis ≥ min_vis + 20% → OPERABLE
                good_ceiling = ceiling_ft is None or ceiling_ft >= da_ft + 200
                good_vis = vis_m is None or vis_m >= min_vis_m * 1.20
                if good_ceiling and good_vis:
                    status = ApproachStatus.OPERABLE
                    note = ""
                else:
                    status = ApproachStatus.MARGINAL
                    note = "Margens abaixo de 20% / 200 ft sobre os mínimos"

            results.append(
                ApproachResult(
                    procedure=procedure,
                    status=status,
                    ceiling_ft=ceiling_ft,
                    vis_m=vis_m,
                    min_ceiling_ft=da_ft,
                    min_vis_m=min_vis_m,
                    margin_ceiling_pct=round(margin_ceiling_pct, 1) if margin_ceiling_pct is not None else None,
                    margin_vis_pct=round(margin_vis_pct, 1) if margin_vis_pct is not None else None,
                    note=note,
                )
            )

        return results
