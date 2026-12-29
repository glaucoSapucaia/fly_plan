"""Interface web de demonstração — flyplan (Módulos 1 e 2).

Roda os mesmos serviços da CLI sem lógica duplicada.

Uso:
    cd app
    uv run streamlit run dispatch/ui.py
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parents[1]
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))

import streamlit as st

from airports.models.runway_check import CheckStatus
from airports.services.alternate import AlternateFinder
from airports.services.runway import RunwayChecker
from airports.storage.repo import AirportRepository, UnknownAirport as UnknownAirportV2
from dispatch.models.aircraft import Aircraft
from dispatch.models.flight import Flight
from dispatch.services.airports import UnknownAirport, airport_position
from dispatch.services.calibration import calibrate as run_calibration
from dispatch.services.equipment import missing_for_ifr
from dispatch.services.fuel import FuelPlanner
from dispatch.services.units import hhmm, liters_to_kg, parse_hhmm
from dispatch.services.weights import compute_weights
from dispatch.storage.repo import AircraftRepository

st.set_page_config(
    page_title="flyplan",
    page_icon=":small_airplane:",
    layout="centered",
)

_STATUS_COLOR = {
    CheckStatus.OK: "🟢",
    CheckStatus.CAUTION: "🟡",
    CheckStatus.IMPERATIVE: "🔴",
    CheckStatus.SKIPPED: "⚪",
}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _load_aircraft_repo() -> AircraftRepository:
    return AircraftRepository()


def _aircraft_choices(repo: AircraftRepository) -> list[str]:
    return [a.registration for a in repo.list()]


def _load_airports_repo() -> AirportRepository:
    return AirportRepository()


def _render_aircraft_summary(aircraft: Aircraft) -> None:
    st.caption(
        f"{aircraft.model} | categoria {aircraft.category} | "
        f"MTOW {aircraft.weights.mtow_kg:.0f} kg | "
        f"equipamentos: {', '.join(aircraft.equipment) or 'nenhum'}"
    )


# ---------------------------------------------------------------------------
# Página: Despacho
# ---------------------------------------------------------------------------

def page_dispatch() -> None:
    st.header("Despacho de voo")

    airports_repo = _load_airports_repo()
    if airports_repo.stale_warning:
        st.warning(airports_repo.stale_warning)
    st.caption(airports_repo.cycle_info())

    repo = _load_aircraft_repo()
    registrations = _aircraft_choices(repo)
    if not registrations:
        st.warning("Nenhuma aeronave cadastrada. Use a aba 'Cadastrar aeronave' ou rode `flyplan aircraft seed`.")
        return

    with st.form("dispatch_form", border=True):
        col_a, col_b = st.columns(2)
        registration = col_a.selectbox("Aeronave (matrícula)", registrations)
        origin = col_a.text_input("Origem (ICAO)", value="SBSP", max_chars=4).upper()
        destination = col_a.text_input("Destino (ICAO)", value="SBRJ", max_chars=4).upper()
        eobt_raw = col_a.text_input("EOBT (UTC AAAA-MM-DDTHH:MM)", value="2026-12-20T12:00")
        rules = col_b.selectbox("Regra de voo", ["vfr", "ifr"])
        period = col_b.selectbox("Turno", ["day", "night"])
        alternate_raw = col_b.text_input(
            "Alternativa (ICAO) — deixe em branco para sugestão automática (IFR)", value=""
        ).upper()

        col_c, col_d = st.columns(2)
        pilot_kg = col_c.number_input("Piloto (kg)", min_value=30, value=80)
        bag_kg = col_c.number_input("Bagagem (kg)", min_value=0, value=10)
        pax_raw = col_d.text_area("Peso de cada pax (kg), um por linha", value="75")
        extra_fuel_l = col_d.number_input("Combustível EXTRA (L)", min_value=0, value=0)
        condition = col_b.selectbox("Condição de pista", ["dry", "wet", "grass"])

        submitted = st.form_submit_button("Despachar", type="primary")

    if not submitted:
        return

    aircraft = repo.load(registration)
    _render_aircraft_summary(aircraft)

    reasons: list[str] = []
    alternate = alternate_raw.strip() or None
    suggested_alternate: str | None = None

    # Sugestão automática de alternativa IFR
    if rules == "ifr" and not alternate:
        finder = AlternateFinder(airports_repo)
        candidate = finder.suggest(destination, aircraft)
        if candidate:
            alternate = candidate.airport.icao
            suggested_alternate = alternate
            st.info(
                f"🧭 Alternativa sugerida automaticamente: **{candidate.airport.icao}** "
                f"({candidate.airport.name}) — {candidate.distance_nm:.0f} NM | "
                f"IAP: {', '.join(candidate.iap_match)}"
            )
        else:
            st.warning("Nenhuma alternativa IFR elegível encontrada no raio. Informe manualmente se necessário.")

    try:
        eobt = dt.datetime.fromisoformat(eobt_raw.strip())
        pax_kg = [float(line) for line in pax_raw.splitlines() if line.strip()]
        flight = Flight(
            registration=aircraft.registration,
            origin=origin,
            destination=destination,
            alternate=alternate,
            eobt=eobt,
            rules=rules,  # type: ignore[arg-type]
            period=period,  # type: ignore[arg-type]
            pilot_kg=float(pilot_kg),
            pax_kg=pax_kg,
            baggage_kg=float(bag_kg),
            extra_fuel_l=float(extra_fuel_l),
        )
        airport_position(flight.origin)
        airport_position(flight.destination)
        if flight.alternate:
            airport_position(flight.alternate)
    except (UnknownAirport, UnknownAirportV2) as exc:
        st.error(str(exc))
        return
    except Exception as exc:
        st.error(f"Entrada inválida: {exc}")
        return

    if rules == "ifr":
        missing = missing_for_ifr(aircraft)
        if missing:
            reasons.append(f"equipamento mínimo IFR faltante: {', '.join(missing)}")

    try:
        planner = FuelPlanner(aircraft, flight, extra_fuel_l=flight.extra_fuel_l)
        fuel_plan = planner.plan()
    except ValueError as exc:
        reasons.append(str(exc))
        fuel_plan = None

    block_l = endurance_min = None
    weights = None
    balance = None
    if fuel_plan is not None:
        block_l = planner.block_l(fuel_plan)
        endurance_min = planner.endurance_min(fuel_plan)
        weights = compute_weights(
            aircraft, flight,
            block_fuel_l=block_l,
            burn_to_destination_l=fuel_plan.main_leg.total_l,
        )
        if block_l > aircraft.weights.fuel_capacity_l:
            reasons.append(
                f"total a decolar excede capacidade utilizável ({aircraft.weights.fuel_capacity_l:.0f} L)"
            )
        for check in weights.checks:
            if check.exceeded:
                reasons.append(
                    f"{check.label} excedido em {abs(check.margin_kg):.1f} kg"
                )

        # Peso e balanceamento (Módulo 4)
        from wb.services.planner import BalancePlanner
        from wb.models.balance import BalanceStatus

        balance = BalancePlanner().plan(
            aircraft, flight, block_l,
            burn_to_destination_l=fuel_plan.main_leg.total_l,
            weight_summary=weights,
        )
        if balance.status in (BalanceStatus.OUT_FWD, BalanceStatus.OUT_AFT):
            reasons.extend(balance.reasons or ["CG fora do envelope cadastrado"])

    # Resumo
    st.subheader("Resumo do voo")
    info = {
        "Voo": f"{flight.origin} → {flight.destination} ({flight.rules.upper()} {flight.period})",
        "EOBT (UTC)": flight.eobt.strftime("%Y-%m-%d %H:%M"),
        "Distância": f"{fuel_plan.main_leg.distance_nm:.0f} NM" if fuel_plan else "—",
        "EET": hhmm(fuel_plan.eet_min) if fuel_plan else "—",
        "Autonomia": hhmm(endurance_min) if endurance_min is not None else "—",
        "Pax / bagagem": f"{flight.pax_count} pax ({flight.pax_total_kg:.0f} kg) / {flight.baggage_kg:.0f} kg",
    }
    if flight.alternate:
        label = "Alternativa (auto)" if suggested_alternate else "Alternativa"
        info[label] = f"{flight.destination} → {flight.alternate}"
    st.table(info)

    # Combustível
    if fuel_plan is not None:
        density = aircraft.fuel.fuel_density_kg_per_l
        fuel_rows = [
            ("Táxi", fuel_plan.main_leg.taxi_l),
            ("Subida", fuel_plan.main_leg.climb_l),
            ("Cruzeiro", fuel_plan.main_leg.cruise_l),
            ("Descida", fuel_plan.main_leg.descent_l),
        ]
        if fuel_plan.alternate_leg is not None:
            fuel_rows.append(("Alternativa (ar)", fuel_plan.alternate_leg.airborne_l))
        fuel_rows.append((f"Reserva final ({fuel_plan.reserve_minutes} min)", fuel_plan.reserve_l))
        if flight.rules == "ifr":
            fuel_rows.append(("Contingência 10%", fuel_plan.contingency_l))
        fuel_rows.append(("Mínimo", fuel_plan.minimum_l))
        if flight.extra_fuel_l:
            fuel_rows.append(("EXTRA (piloto)", flight.extra_fuel_l))
        fuel_rows.append(("Total a decolar", block_l))
        st.subheader("Combustível")
        st.table({
            "Fase": [r[0] for r in fuel_rows],
            "Litros": [f"{r[1]:.1f}" for r in fuel_rows],
        })
        st.caption(f"Total = {liters_to_kg(block_l, density):.1f} kg (densidade {density} kg/L).")

    # Pesos
    if weights is not None:
        st.subheader("Pesos previstos")
        st.table({
            "Peso": [c.label for c in weights.checks],
            "Previsto (kg)": [f"{c.actual_kg:.1f}" for c in weights.checks],
            "Limite (kg)": [f"{c.limit_kg:.0f}" for c in weights.checks],
            "Margem (kg)": [f"{c.margin_kg:+.1f}" for c in weights.checks],
        })

    # Peso e balanceamento (Módulo 4)
    if balance is not None:
        st.subheader("Peso e balanceamento")
        if balance.status.value == "SEM_ENVELOPE":
            for w in balance.warnings:
                st.warning(f"⚠ {w}")
            for r in balance.reasons:
                st.error(f"• {r}")
        else:
            st.table({
                "Estação": [s.label for s in balance.stations],
                "Peso (kg)": [f"{s.weight_kg:.1f}" for s in balance.stations],
                "Braço (in)": [f"{s.arm_in:.1f}" for s in balance.stations],
                "Momento (kg·in)": [f"{s.moment_kg_in:.0f}" for s in balance.stations],
            })
            phase_rows = {
                "Fase": [p.phase for p in balance.phases],
                "Peso (kg)": [f"{p.weight_kg:.1f}" for p in balance.phases],
                "CG (in)": [f"{p.cg_in:.2f}" if p.cg_in is not None else "—" for p in balance.phases],
                "Mín. dianteiro (in)": [f"{p.fwd_limit_in:.2f}" if p.fwd_limit_in is not None else "—" for p in balance.phases],
                "Máx. traseiro (in)": [f"{p.aft_limit_in:.2f}" if p.aft_limit_in is not None else "—" for p in balance.phases],
                "Envelope": ["🟢 dentro" if p.inside is not False else "🔴 fora" for p in balance.phases],
            }
            st.table(phase_rows)
            for r in balance.reasons:
                st.error(f"• {r}")
            for s in balance.suggestions:
                st.info(f"→ Sugestão: {s}")

            # Gráfico do envelope com os pontos ZFW/TOW/LW
            env = [(v["cg_in"], v["weight_kg"]) for v in aircraft.cg_envelope]
            if env:
                xs = [p[0] for p in env] + [env[0][0]]
                ys = [p[1] for p in env] + [env[0][1]]
                phase_points = [
                    (p.phase, p.cg_in, p.weight_kg) for p in balance.phases if p.cg_in is not None
                ]
                title = "Envelope de CG — ZFW / TOW / LW"
                rendered = False
                # Preferência: matplotlib (grupo ui). Fallback: altair, que acompanha
                # o streamlit, para o gráfico nunca sumir por ambiente incompleto.
                try:
                    import matplotlib
                    matplotlib.use("Agg")
                    import matplotlib.pyplot as plt

                    fig, ax = plt.subplots(figsize=(6, 4))
                    ax.plot(xs, ys, "-o", color="#1f77b4", label="Envelope")
                    colors = {"ZFW": "#2ca02c", "TOW": "#d62728", "LW": "#ff7f0e"}
                    for phase_name, cg, weight in phase_points:
                        ax.plot(cg, weight, "o", color=colors.get(phase_name, "gray"), markersize=8)
                        ax.annotate(phase_name, (cg, weight), textcoords="offset points", xytext=(6, 4))
                    ax.set_xlabel("CG (in)")
                    ax.set_ylabel("Peso (kg)")
                    ax.set_title(title)
                    ax.grid(True, alpha=0.3)
                    st.pyplot(fig)
                    plt.close(fig)
                    rendered = True
                except ImportError:
                    rendered = False
                except Exception as chart_exc:
                    st.caption(f"Gráfico matplotlib indisponível: {chart_exc}")
                    rendered = False

                if not rendered:
                    try:
                        import altair as alt
                        import pandas as pd

                        env_df = pd.DataFrame({"CG (in)": xs, "Peso (kg)": ys})
                        pts_df = pd.DataFrame(
                            [
                                {"Fase": name, "CG (in)": cg, "Peso (kg)": weight}
                                for name, cg, weight in phase_points
                            ]
                        )
                        base_x = alt.X("CG (in):Q", scale=alt.Scale(zero=False))
                        base_y = alt.Y("Peso (kg):Q", scale=alt.Scale(zero=False))
                        line = (
                            alt.Chart(env_df)
                            .mark_line(point=True)
                            .encode(x=base_x, y=base_y, tooltip=["CG (in)", "Peso (kg)"])
                        )
                        points = (
                            alt.Chart(pts_df)
                            .mark_point(size=140)
                            .encode(
                                x=base_x,
                                y=base_y,
                                color=alt.Color("Fase:N", legend=alt.Legend(title="Fase")),
                                tooltip=["Fase", "CG (in)", "Peso (kg)"],
                            )
                        )
                        st.altair_chart(
                            (line + points).properties(title=title),
                            use_container_width=True,
                        )
                        rendered = True
                    except Exception as chart_exc:
                        st.caption(f"Gráfico do envelope indisponível: {chart_exc}")

    # Checagem de pista do destino
    try:
        dest_airport = airports_repo.get(destination)
        if dest_airport.runways:
            st.subheader(f"Checagem de pista — {destination}")
            checker = RunwayChecker(aircraft, landing_weight_kg=weights.checks[1].actual_kg if weights else None)
            for rwy in dest_airport.runways:
                result = checker.check(destination, rwy, condition=condition)  # type: ignore[arg-type]
                overall_icon = _STATUS_COLOR[result.overall]
                with st.expander(f"{overall_icon} Pista {rwy.designator} — {result.overall.value}"):
                    rwy_data = {
                        "Item": [i.item for i in result.items],
                        "Real": [str(i.actual) if i.actual is not None else "—" for i in result.items],
                        "Requerido": [str(i.required) if i.required is not None else "—" for i in result.items],
                        "Margem": [f"{i.margin_pct:+.1f}%" if i.margin_pct is not None else "—" for i in result.items],
                        "Status": [f"{_STATUS_COLOR[i.status]} {i.status.value}" for i in result.items],
                    }
                    st.table(rwy_data)
                    for item in result.items:
                        if item.note:
                            st.caption(f"{item.item}: {item.note}")
    except (UnknownAirportV2, UnknownAirport):
        pass  # aeródromo não na base, não bloqueia o despacho

    # -- Meteorologia (Módulo 3) ------------------------------------------------
    try:
        from weather.storage.repo import WeatherRepository
        from weather.services.vfr_checker import VfrChecker
        from weather.services.ifr_checker import IfrChecker
        from weather.services.metar_parser import decode_metar_text
        from weather.services.taf_parser import decode_taf_text

        wx_repo = WeatherRepository()
        metar_dest = wx_repo.get_metar(destination)
        taf_dest = wx_repo.get_taf(destination)

        st.subheader("Meteorologia")
        st.caption("⚠ Dados de protótipo — verificar REDEMET antes do voo")

        if metar_dest:
            with st.expander(f"METAR {destination} (raw + decodificado)", expanded=True):
                st.code(metar_dest.raw)
                st.text(decode_metar_text(metar_dest))

        if rules == "vfr" and metar_dest:
            try:
                apt_dest = airports_repo.get(destination)
                airspace = apt_dest.airspace_class
            except Exception:
                airspace = "D"
            vfr_checker = VfrChecker()
            result_vfr = vfr_checker.check_metar(metar_dest, period, airspace)  # type: ignore[arg-type]
            icon_map = {"GO": "🟢", "ATENÇÃO": "🟡", "NO-GO": "🔴"}
            icon = icon_map.get(result_vfr.status.value, "⚪")
            if result_vfr.status.value == "NO-GO":
                st.error(f"{icon} GO/NO-GO VFR [{airspace}]: **{result_vfr.status.value}**")
                for r in result_vfr.reasons:
                    st.error(f"  • {r}")
            elif result_vfr.status.value == "ATENÇÃO":
                st.warning(f"{icon} GO/NO-GO VFR [{airspace}]: **{result_vfr.status.value}**")
                for w in result_vfr.warnings:
                    st.warning(f"  ⚠ {w}")
            else:
                st.success(f"{icon} GO/NO-GO VFR [{airspace}]: **{result_vfr.status.value}**")

        if rules == "ifr" and taf_dest and fuel_plan is not None:
            eta = flight.eobt + dt.timedelta(minutes=fuel_plan.eet_min)
            if eta.tzinfo is None:
                eta = eta.replace(tzinfo=dt.timezone.utc)
            eta_from = eta - dt.timedelta(hours=1)
            eta_to = eta + dt.timedelta(hours=1)
            iap_minima = wx_repo.iap_minima_table()
            ifr_checker = IfrChecker(iap_minima)
            approaches = ifr_checker.check(destination, taf_dest, eta_from, eta_to, aircraft.category)
            if approaches:
                st.subheader(f"Aproximações IFR — {destination}")
                _ap_icons = {"OPERÁVEL": "🟢", "MARGEM MENOR": "🟡", "NÃO RECOMENDADO": "🟠", "ABAIXO DOS MÍNIMOS": "🔴", "SEM DADOS": "⚪"}
                st.table({
                    "Procedimento": [a.procedure for a in approaches],
                    "Status": [f"{_ap_icons.get(a.status.value,'⚪')} {a.status.value}" for a in approaches],
                    "Teto TAF (ft)": [a.ceiling_ft if a.ceiling_ft is not None else "—" for a in approaches],
                    "Vis TAF (m)": [a.vis_m if a.vis_m is not None else "—" for a in approaches],
                    "Mín. Teto (ft)": [a.min_ceiling_ft if a.min_ceiling_ft is not None else "—" for a in approaches],
                    "Mín. Vis (m)": [a.min_vis_m if a.min_vis_m is not None else "—" for a in approaches],
                })
                with st.expander("TAF decodificado"):
                    st.text(decode_taf_text(taf_dest))
    except Exception as _wx_exc:
        st.info(f"Meteorologia indisponível nesta sessão: {_wx_exc}")

    if reasons:
        st.error("NO-GO — " + "; ".join(reasons))
    else:
        st.success("GO — combustível mínimo e pesos dentro dos limites.")

    with st.expander("Calibrar com voo real (opcional)"):
        obs_fuel = st.number_input("Combustível embarcado observado (L)", min_value=0.0)
        obs_eet = st.text_input("EET observado (hh:mm)", value="")
        if st.button("Comparar planejado × observado"):
            if not obs_fuel or not obs_eet.strip():
                st.warning("Informe combustível observado e EET observado.")
            elif fuel_plan is not None:
                result_cal = run_calibration(
                    planned_block_l=block_l,
                    planned_eet_min=fuel_plan.eet_min,
                    observed_block_l=float(obs_fuel),
                    observed_eet_min=parse_hhmm(obs_eet),
                )
                st.table({
                    "Grandeza": ["Combustível (L)", "EET"],
                    "Planejado": [f"{result_cal.planned_block_l:.1f}", hhmm(result_cal.planned_eet_min)],
                    "Observado": [f"{result_cal.observed_block_l:.1f}", hhmm(result_cal.observed_eet_min)],
                    "Desvio": [
                        f"{result_cal.fuel_delta_l:+.1f} L ({result_cal.fuel_delta_pct:+.1f}%)",
                        f"{result_cal.eet_delta_min:+.1f} min",
                    ],
                    "Status": [
                        "✅ OK" if abs(result_cal.fuel_delta_pct) <= 10 else "❌ FORA",
                        "✅ OK" if abs(result_cal.eet_delta_min) <= 5 else "❌ FORA",
                    ],
                })


# ---------------------------------------------------------------------------
# Página: Aeródromos
# ---------------------------------------------------------------------------

def page_airports() -> None:
    st.header("Aeródromos")

    airports_repo = _load_airports_repo()
    if airports_repo.stale_warning:
        st.warning(airports_repo.stale_warning)
    st.caption(airports_repo.cycle_info())

    tab_show, tab_check, tab_alternates = st.tabs(["Consultar", "Checar pista", "Alternativas IFR"])

    # -- aba Consultar -------------------------------------------------------
    with tab_show:
        icao_input = st.text_input("Código ICAO", value="SBSP", max_chars=4).upper()
        if st.button("Buscar", key="btn_show"):
            try:
                airport = airports_repo.get(icao_input)
            except UnknownAirportV2 as exc:
                st.error(str(exc))
                return

            col_a, col_b = st.columns(2)
            col_a.metric("ICAO", airport.icao)
            col_b.metric("Elevação", f"{airport.elevation_ft:.0f} ft")

            st.table({
                "Campo": ["Nome", "Cidade/UF", "Coordenadas", "Combustível", "Balizamento",
                          "Horário", "IAP disponíveis", "Serviços"],
                "Valor": [
                    airport.name,
                    f"{airport.city} / {airport.uf}",
                    f"{airport.lat:.4f}  {airport.lon:.4f}",
                    "Sim" if airport.has_fuel else "Não",
                    "Sim" if airport.has_lighting else "Não",
                    airport.operating_hours or "—",
                    ", ".join(airport.iap_available) or "—",
                    ", ".join(airport.services) or "—",
                ],
            })

            if airport.runways:
                st.subheader("Pistas")
                st.table({
                    "Pista": [r.designator for r in airport.runways],
                    "LDA (m)": [r.lda_m for r in airport.runways],
                    "TODA (m)": [r.toda_m or "—" for r in airport.runways],
                    "Largura (m)": [r.width_m for r in airport.runways],
                    "PCN": [r.pcn or "—" for r in airport.runways],
                    "Superfície": [r.surface for r in airport.runways],
                })

    # -- aba Checar pista ----------------------------------------------------
    with tab_check:
        aircraft_repo = _load_aircraft_repo()
        registrations = _aircraft_choices(aircraft_repo)

        col_a, col_b, col_c = st.columns(3)
        icao_check = col_a.text_input("ICAO aeródromo", value="SBSP", max_chars=4, key="icao_check").upper()
        reg_check = col_b.selectbox("Aeronave", registrations, key="reg_check") if registrations else None
        cond_check = col_c.selectbox("Condição", ["dry", "wet", "grass"], key="cond_check")
        lw_check = col_a.number_input("Peso de pouso (kg) — 0 = usar MTOW", min_value=0, value=0, key="lw_check")

        if st.button("Checar", key="btn_check") and reg_check:
            try:
                airport = airports_repo.get(icao_check)
            except UnknownAirportV2 as exc:
                st.error(str(exc))
                return

            aircraft = aircraft_repo.load(reg_check)
            lw = float(lw_check) if lw_check > 0 else None
            checker = RunwayChecker(aircraft, landing_weight_kg=lw)

            st.subheader(f"Checagem — {airport.icao} ({airport.name}) | {aircraft.registration} | {cond_check}")

            if not airport.runways:
                st.info("Nenhuma pista cadastrada para este aeródromo na base.")
            else:
                for rwy in airport.runways:
                    result = checker.check(airport.icao, rwy, condition=cond_check)  # type: ignore[arg-type]
                    icon = _STATUS_COLOR[result.overall]
                    with st.expander(f"{icon} Pista {rwy.designator} — **{result.overall.value}**", expanded=True):
                        st.table({
                            "Item": [i.item for i in result.items],
                            "Real": [str(i.actual) if i.actual is not None else "—" for i in result.items],
                            "Requerido": [str(i.required) if i.required is not None else "—" for i in result.items],
                            "Margem": [f"{i.margin_pct:+.1f}%" if i.margin_pct is not None else "—" for i in result.items],
                            "Status": [f"{_STATUS_COLOR[i.status]} {i.status.value}" for i in result.items],
                        })
                        for item in result.items:
                            if item.note:
                                st.caption(f"{item.item}: {item.note}")

    # -- aba Alternativas IFR ------------------------------------------------
    with tab_alternates:
        aircraft_repo2 = _load_aircraft_repo()
        registrations2 = _aircraft_choices(aircraft_repo2)

        col_a2, col_b2 = st.columns(2)
        icao_alt = col_a2.text_input("ICAO destino", value="SBSP", max_chars=4, key="icao_alt").upper()
        reg_alt = col_b2.selectbox("Aeronave", registrations2, key="reg_alt") if registrations2 else None
        lw_alt = col_a2.number_input("Peso de pouso (kg) — 0 = usar MTOW", min_value=0, value=0, key="lw_alt")

        if st.button("Buscar alternativas", key="btn_alt") and reg_alt:
            aircraft = aircraft_repo2.load(reg_alt)
            lw = float(lw_alt) if lw_alt > 0 else None
            finder = AlternateFinder(airports_repo)
            candidates = finder.find(icao_alt, aircraft, landing_weight_kg=lw)

            if not candidates:
                st.warning(f"Nenhuma alternativa IFR elegível no raio a partir de {icao_alt}.")
            else:
                st.table({
                    "ICAO": [c.airport.icao for c in candidates],
                    "Nome": [c.airport.name for c in candidates],
                    "Distância (NM)": [f"{c.distance_nm:.0f}" for c in candidates],
                    "IAP compatíveis": [", ".join(c.iap_match) for c in candidates],
                    "Pista OK": ["✓" if c.runway_ok else "⚠" for c in candidates],
                })


# ---------------------------------------------------------------------------
# Página: Cadastrar aeronave
# ---------------------------------------------------------------------------

def page_add_aircraft() -> None:
    st.header("Cadastrar aeronave")
    st.caption("Mesmos campos do `flyplan aircraft add`.")

    with st.form("add_aircraft_form", border=True):
        col_a, col_b = st.columns(2)
        registration = col_a.text_input("Matrícula", value="PR-XYZ").strip().upper()
        model = col_a.text_input("Modelo", value="C172S")
        engine_type = col_a.selectbox("Motor", ["piston", "turboprop", "jet"])
        category = col_b.selectbox("Categoria de mínimos", ["A", "B", "C", "D"])
        vs_kt = col_b.number_input("Vs (kt)", min_value=1, value=48)
        vy_kt = col_b.number_input("Vy (kt) — 0 = não informar", min_value=0, value=74)
        vref_kt = col_b.number_input("Vref (kt) — 0 = não informar", min_value=0, value=61)

        st.subheader("Consumo e trecho")
        col_c, col_d = st.columns(2)
        cruise_tas_kt = col_c.number_input("TAS de cruzeiro (kt)", min_value=1, value=122)
        taxi_lph = col_c.number_input("Consumo táxi (L/h)", min_value=0.1, value=10.0)
        climb_lph = col_c.number_input("Consumo subida (L/h)", min_value=0.1, value=42.0)
        cruise_lph = col_c.number_input("Consumo cruzeiro (L/h)", min_value=0.1, value=40.0)
        descent_lph = col_c.number_input("Consumo descida (L/h)", min_value=0.1, value=16.0)
        climb_time_min = col_d.number_input("Tempo subida (min)", min_value=0.0, value=10.0)
        climb_distance_nm = col_d.number_input("Distância subida (NM)", min_value=0.0, value=12.0)
        descent_time_min = col_d.number_input("Tempo descida (min)", min_value=0.0, value=10.0)
        descent_distance_nm = col_d.number_input("Distância descida (NM)", min_value=0.0, value=15.0)
        taxi_time_min = col_d.number_input("Tempo táxi (min)", min_value=0.0, value=8.0)
        density = col_d.number_input("Densidade (kg/L)", min_value=0.1, value=0.71)

        st.subheader("Pesos e limites")
        col_e, col_f = st.columns(2)
        empty_kg = col_e.number_input("Peso vazio (kg)", min_value=1, value=767)
        mtow_kg = col_e.number_input("MTOW (kg)", min_value=1, value=1157)
        mlw_kg = col_f.number_input("MLW (kg)", min_value=1, value=1157)
        mzfw_kg = col_f.number_input("MZFW (kg)", min_value=1, value=1090)
        fuel_capacity_l = col_e.number_input("Combustível utilizável (L)", min_value=1, value=212)

        acn_input = col_f.number_input(
            "ACN (AFM) — somente MTOW > 5700 kg; 0 = não aplicável", min_value=0.0, value=0.0
        )

        equipment_raw = st.text_input("Equipamentos separados por vírgula", value="GNSS, VOR")
        submitted = st.form_submit_button("Salvar matrícula", type="primary")

    if not submitted:
        return

    data = {
        "registration": registration,
        "model": model,
        "engine_type": engine_type,
        "category": category,
        "vs_kt": float(vs_kt),
        "vy_kt": float(vy_kt) or None,
        "vref_kt": float(vref_kt) or None,
        "acn": float(acn_input) if acn_input > 0 else None,
        "fuel": {
            "taxi_lph": taxi_lph,
            "climb_lph": climb_lph,
            "cruise_lph": cruise_lph,
            "descent_lph": descent_lph,
            "cruise_tas_kt": cruise_tas_kt,
            "climb_time_min": climb_time_min,
            "climb_distance_nm": climb_distance_nm,
            "descent_time_min": descent_time_min,
            "descent_distance_nm": descent_distance_nm,
            "taxi_time_min": taxi_time_min,
            "fuel_density_kg_per_l": density,
        },
        "weights": {
            "empty_kg": empty_kg,
            "mtow_kg": mtow_kg,
            "mlw_kg": mlw_kg,
            "mzfw_kg": mzfw_kg,
            "fuel_capacity_l": fuel_capacity_l,
        },
        "equipment": [i.strip().upper() for i in equipment_raw.split(",") if i.strip()],
    }

    try:
        aircraft = Aircraft.model_validate(data)
    except Exception as exc:
        st.error(f"Cadastro inválido: {exc}")
        return

    aircraft_repo = _load_aircraft_repo()
    path = aircraft_repo.save(aircraft)
    st.success(f"{aircraft.registration} ({aircraft.model}) salvo em {path}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    st.title("✈ flyplan — EFB Brasil")
    st.caption("Combustível mínimo RBAC 91 · Pesos previstos · Peso e balanceamento com envelope de CG · Aeródromos ROTAER · Alternativa IFR automática")

    page = st.sidebar.radio(
        "Navegação",
        ["Despachar", "Aeródromos", "Cadastrar aeronave"],
    )

    if page == "Despachar":
        page_dispatch()
    elif page == "Aeródromos":
        page_airports()
    else:
        page_add_aircraft()

    st.sidebar.caption(
        "Dados locais em app/data/ (FLYPLAN_DATA_DIR para isolamento). "
        "Meteo: dados de protótipo (Módulo 3). W&B completo (Módulo 4). NOTAMs chegam no Módulo 5."
    )


main()
