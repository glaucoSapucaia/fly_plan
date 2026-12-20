"""Interface web de demonstracao do modulo dispatch (Streamlit).

Roda os mesmos servicos da CLI (`FuelPlanner`, `compute_weights`,
`missing_for_ifr`, calibracao), sem logica duplicada.

Uso:
    cd app
    uv sync --group ui
    uv run streamlit run dispatch/ui.py
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

# Garante que app/ está no sys.path quando rodando no Streamlit Cloud,
# onde o pacote não é instalado via pyproject.toml.
_APP_DIR = Path(__file__).resolve().parents[1]
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))

import streamlit as st

from dispatch.models.aircraft import Aircraft
from dispatch.models.flight import Flight
from dispatch.services.airports import UnknownAirport, airport_position
from dispatch.services.calibration import calibrate as run_calibration
from dispatch.services.equipment import missing_for_ifr
from dispatch.services.fuel import FuelPlanner
from dispatch.services.units import hhmm, liters_to_kg, parse_hhmm
from dispatch.services.weights import compute_weights
from dispatch.storage.repo import AircraftRepository

st.set_page_config(page_title="flyplan - dispatch", page_icon=":small_airplane:", layout="centered")


def _load_aircraft_repo() -> AircraftRepository:
    return AircraftRepository()


def _aircraft_choices(repo: AircraftRepository) -> list[str]:
    return [a.registration for a in repo.list()] or []


def _render_aircraft_summary(aircraft: Aircraft) -> None:
    st.caption(
        f"{aircraft.model} | categoria {aircraft.category} | "
        f"equipamentos: {', '.join(aircraft.equipment) or 'nenhum'}"
    )


def page_dispatch() -> None:
    st.header("Despacho de voo")
    repo = _load_aircraft_repo()
    registrations = _aircraft_choices(repo)
    if not registrations:
        st.warning(
            "Nenhuma aeronave cadastrada. Use a aba 'Cadastrar aeronave' "
            "ou rode `flyplan aircraft seed`."
        )
        return

    with st.form("dispatch_form", border=True):
        col_a, col_b = st.columns(2)
        registration = col_a.selectbox("Aeronave (matricula)", registrations)
        origin = col_a.text_input("Origem (ICAO)", value="SBSP", max_chars=4).upper()
        destination = col_a.text_input("Destino (ICAO)", value="SBRJ", max_chars=4).upper()
        eobt_raw = col_a.text_input("EOBT (UTC AAAA-MM-DDTHH:MM)", value="2026-12-11T12:00")
        rules = col_b.selectbox("Regra de voo", ["vfr", "ifr"])
        period = col_b.selectbox("Turno", ["day", "night"])
        alternate_raw = col_b.text_input(
            "Alternativa (ICAO) - obrigatoria para IFR nesta fase", value=""
        ).upper()

        col_c, col_d = st.columns(2)
        pilot_kg = col_c.number_input("Piloto (kg)", min_value=30, value=80)
        bag_kg = col_c.number_input("Bagagem (kg)", min_value=0, value=10)
        pax_raw = col_d.text_area("Peso de cada pax (kg), um por linha", value="75")
        extra_fuel_l = col_d.number_input("Combustivel EXTRA (L)", min_value=0, value=0)

        submitted = st.form_submit_button("Despachar", type="primary")

    if not submitted:
        return

    aircraft = repo.load(registration)
    _render_aircraft_summary(aircraft)

    reasons: list[str] = []
    alternate = alternate_raw.strip() or None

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
    except UnknownAirport as exc:
        st.error(str(exc))
        st.info("A base completa de aerodromos (ROTAER) chega no proximo modulo.")
        return
    except Exception as exc:
        st.error(f"entrada invalida: {exc}")
        return

    if rules == "ifr":
        missing = missing_for_ifr(aircraft)
        if missing:
            reasons.append(f"equipamento minimo IFR faltante: {', '.join(missing)}")

    try:
        planner = FuelPlanner(aircraft, flight, extra_fuel_l=flight.extra_fuel_l)
        fuel_plan = planner.plan()
    except ValueError as exc:
        reasons.append(str(exc))
        fuel_plan = None

    block_l = endurance_min = None
    weights = None
    if fuel_plan is not None:
        block_l = planner.block_l(fuel_plan)
        endurance_min = planner.endurance_min(fuel_plan)
        weights = compute_weights(
            aircraft,
            flight,
            block_fuel_l=block_l,
            burn_to_destination_l=fuel_plan.main_leg.total_l,
        )
        if block_l > aircraft.weights.fuel_capacity_l:
            reasons.append(
                f"total a decolar excede capacidade utilizavel "
                f"({aircraft.weights.fuel_capacity_l:.0f} L)"
            )
        for check in weights.checks:
            if check.exceeded:
                reasons.append(
                    f"{check.label} excedido em {abs(check.margin_kg):.1f} kg "
                    f"(previsto {check.actual_kg:.1f} kg, limite {check.limit_kg:.0f} kg)"
                )

    st.subheader("Resumo")
    info = {
        "Voo": f"{flight.origin} -> {flight.destination} ({flight.rules.upper()} {flight.period})",
        "EOBT (UTC)": flight.eobt.strftime("%Y-%m-%d %H:%M"),
        "Distancia": f"{fuel_plan.main_leg.distance_nm:.0f} NM" if fuel_plan else "-",
        "EET": hhmm(fuel_plan.eet_min) if fuel_plan else "-",
        "Autonomia": hhmm(endurance_min) if endurance_min is not None else "-",
        "Pax / bagagem": f"{flight.pax_count} pax ({flight.pax_total_kg:.0f} kg) / {flight.baggage_kg:.0f} kg",
    }
    if flight.alternate:
        info["Alternativa"] = f"{flight.destination} -> {flight.alternate}"
    st.table(info)

    if fuel_plan is not None:
        density = aircraft.fuel.fuel_density_kg_per_l
        fuel_rows = [
            ("Taxi", fuel_plan.main_leg.taxi_l),
            ("Subida", fuel_plan.main_leg.climb_l),
            ("Cruzeiro", fuel_plan.main_leg.cruise_l),
            ("Descida", fuel_plan.main_leg.descent_l),
        ]
        if fuel_plan.alternate_leg is not None:
            fuel_rows.append(("Alternativa (ar)", fuel_plan.alternate_leg.airborne_l))
        fuel_rows.append(
            (f"Reserva final ({fuel_plan.reserve_minutes} min)", fuel_plan.reserve_l)
        )
        if flight.rules == "ifr":
            fuel_rows.append(("Contingencia 10%", fuel_plan.contingency_l))
        fuel_rows.append(("Minimo", fuel_plan.minimum_l))
        if flight.extra_fuel_l:
            fuel_rows.append(("EXTRA (piloto)", flight.extra_fuel_l))
        fuel_rows.append(("Total a decolar", block_l))
        st.subheader("Combustivel")
        st.table(
            {
                "Fase": [row[0] for row in fuel_rows],
                "Litros": [f"{row[1]:.1f}" for row in fuel_rows],
            }
        )
        st.caption(
            f"Total a decolar equivale a {liters_to_kg(block_l, density):.1f} kg "
            f"(densidade {density} kg/L)."
        )

    if weights is not None:
        st.subheader("Pesos previstos")
        st.table(
            {
                "Peso": [c.label for c in weights.checks],
                "Previsto (kg)": [f"{c.actual_kg:.1f}" for c in weights.checks],
                "Limite (kg)": [f"{c.limit_kg:.0f}" for c in weights.checks],
                "Margem (kg)": [f"{c.margin_kg:+.1f}" for c in weights.checks],
            }
        )

    if reasons:
        st.error("NO-GO - " + "; ".join(reasons))
    else:
        st.success("GO - combustivel minimo e pesos dentro dos limites.")

    with st.expander("Calibrar com voo real (opcional)"):
        obs_fuel = st.number_input("Combustivel embarcado observado (L)", min_value=0.0)
        obs_eet = st.text_input("EET observado (hh:mm)", value="")
        if st.button("Comparar planejado x observado"):
            if not obs_fuel or not obs_eet.strip():
                st.warning("Informe combustivel observado e EET observado.")
            elif fuel_plan is not None:
                result = run_calibration(
                    planned_block_l=block_l,
                    planned_eet_min=fuel_plan.eet_min,
                    observed_block_l=float(obs_fuel),
                    observed_eet_min=parse_hhmm(obs_eet),
                )
                st.table(
                    {
                        "Grandeza": ["Combustivel a decolar (L)", "EET"],
                        "Planejado": [f"{result.planned_block_l:.1f}", hhmm(result.planned_eet_min)],
                        "Observado": [f"{result.observed_block_l:.1f}", hhmm(result.observed_eet_min)],
                        "Desvio": [
                            f"{result.fuel_delta_l:+.1f} L ({result.fuel_delta_pct:+.1f}%)",
                            f"{result.eet_delta_min:+.1f} min",
                        ],
                        "Status": [
                            "OK" if abs(result.fuel_delta_pct) <= 10 else "FORA",
                            "OK" if abs(result.eet_delta_min) <= 5 else "FORA",
                        ],
                    }
                )
                st.caption("Tolerancias: +-10% combustivel, +-5 min de EET.")


def page_add_aircraft() -> None:
    st.header("Cadastrar aeronave")
    st.caption("Mesmos campos do `flyplan aircraft add`; valores pre-preenchidos de um C172 de referencia.")

    with st.form("add_aircraft_form", border=True):
        col_a, col_b = st.columns(2)
        registration = col_a.text_input("Matricula", value="PR-XYZ").strip().upper()
        model = col_a.text_input("Modelo", value="C172M")
        engine_type = col_a.selectbox("Motor", ["piston", "turboprop", "jet"])
        category = col_b.selectbox("Categoria de minimos", ["A", "B", "C", "D"])
        vs_kt = col_b.number_input("Vs (kt)", min_value=1, value=40)
        vy_kt = col_b.number_input("Vy (kt) - opcional (0 = nao informar)", min_value=0, value=74)

        st.subheader("Consumo e trecho")
        col_c, col_d = st.columns(2)
        cruise_tas_kt = col_c.number_input("TAS de cruzeiro (kt)", min_value=1, value=110)
        taxi_lph = col_c.number_input("Consumo taxi (L/h)", min_value=0.1, value=8.0)
        climb_lph = col_c.number_input("Consumo subida (L/h)", min_value=0.1, value=40.0)
        cruise_lph = col_c.number_input("Consumo cruzeiro (L/h)", min_value=0.1, value=30.0)
        descent_lph = col_c.number_input("Consumo descida (L/h)", min_value=0.1, value=15.0)
        climb_time_min = col_d.number_input("Tempo de subida (min)", min_value=0.0, value=10.0)
        climb_distance_nm = col_d.number_input("Distancia de subida (NM)", min_value=0.0, value=12.0)
        descent_time_min = col_d.number_input("Tempo de descida (min)", min_value=0.0, value=10.0)
        descent_distance_nm = col_d.number_input("Distancia de descida (NM)", min_value=0.0, value=15.0)
        taxi_time_min = col_d.number_input("Tempo de taxi (min)", min_value=0.0, value=8.0)
        density = col_d.number_input("Densidade (kg/L)", min_value=0.1, value=0.71)

        st.subheader("Pesos e limites")
        col_e, col_f = st.columns(2)
        empty_kg = col_e.number_input("Peso vazio (kg)", min_value=1, value=680)
        mtow_kg = col_e.number_input("MTOW (kg)", min_value=1, value=1111)
        mlw_kg = col_f.number_input("MLW (kg)", min_value=1, value=1111)
        mzfw_kg = col_f.number_input("MZFW (kg)", min_value=1, value=1050)
        fuel_capacity_l = col_e.number_input("Combustivel utilizavel (L)", min_value=1, value=144)

        equipment_raw = st.text_input(
            "Equipamentos separados por virgula", value="GNSS, VOR"
        )
        submitted = st.form_submit_button("Salvar matricula", type="primary")

    if not submitted:
        return

    data = {
        "registration": registration,
        "model": model,
        "engine_type": engine_type,
        "category": category,
        "vs_kt": float(vs_kt),
        "vy_kt": float(vy_kt) or None,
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
        "equipment": [
            item.strip().upper() for item in equipment_raw.split(",") if item.strip()
        ],
    }

    try:
        aircraft = Aircraft.model_validate(data)
    except Exception as exc:
        st.error(f"cadastro invalido: {exc}")
        return

    repo = _load_aircraft_repo()
    path = repo.save(aircraft)
    st.success(f"{aircraft.registration} salvo em {path}")


def main() -> None:
    st.title("flyplan - dispatch (demonstracao)")
    st.caption(
        "Combustivel minimo RBAC 91, pesos previstos e cheque de equipamento IFR. "
        "Os calculos sao os mesmos servicos testados da CLI."
    )
    page = st.sidebar.radio("Navegacao", ["Despachar", "Cadastrar aeronave"])
    if page == "Despachar":
        page_dispatch()
    else:
        page_add_aircraft()
    st.sidebar.caption(
        "Dados locais em app/data/ (FLYPLAN_DATA_DIR para isolamento). "
        "Alternativa automatica e meteo chegam nos proximos modulos."
    )


main()
