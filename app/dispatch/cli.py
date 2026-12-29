from __future__ import annotations

import datetime as dt

import rich.table
import typer

from dispatch.models.aircraft import Aircraft
from dispatch.models.flight import Flight
from dispatch.services.equipment import missing_for_ifr
from dispatch.services.calibration import CalibrationResult
from dispatch.services.calibration import calibrate as run_calibration
from dispatch.services.fuel import FuelPlanner
from dispatch.services.units import hhmm, liters_to_kg, parse_hhmm
from dispatch.services.weights import compute_weights
from dispatch.storage.repo import AircraftRepository
from airports.services.alternate import AlternateFinder
from airports.storage.repo import AirportRepository as AirportsRepo
from airports.cli import airport_app
from weather.cli import weather_app

app = typer.Typer(
    help="flyplan - planejamento de voo (Modulo 1: combustivel minimo).",
    no_args_is_help=True,
)
aircraft_app = typer.Typer(no_args_is_help=True)
app.add_typer(aircraft_app, name="aircraft")
app.add_typer(airport_app, name="airport")
app.add_typer(weather_app, name="weather")


# -- aeronaves -------------------------------------------------------------


@aircraft_app.command("seed")
def aircraft_seed() -> None:
    """Grava a aeronave de referencia PR-ABC (C172) no cadastro."""
    repo = AircraftRepository()
    aircraft = Aircraft.model_validate_json(
        (repo.directory / "PR-ABC.json").read_text(encoding="utf-8")
    )
    path = repo.save(aircraft)
    rich.print(f"[green]OK[/] {aircraft.registration} salvo em {path}")


@aircraft_app.command("add")
def aircraft_add() -> None:
    """Cadastro guiado de aeronave: pergunta campo a campo com unidades."""
    repo = AircraftRepository()

    registration = typer.prompt("Matricula (ex.: PR-ABC)").strip().upper()
    existing = repo.directory / f"{registration}.json"
    if existing.exists() and not typer.confirm(
        f"{registration} ja cadastrada; sobrescrever?", default=False
    ):
        rich.print("[yellow]cadastro mantido, nada alterado[/]")
        raise typer.Exit()

    def ask(text: str, default: str = "") -> str:
        return typer.prompt(text, default=default)

    def ask_number(
        text: str, unit: str, default: float | None = None
    ) -> float | None:
        suffix = f" [{unit}]" if unit else ""
        default_text = "" if default is None else str(default)
        raw = typer.prompt(f"{text}{suffix}", default=default_text)
        raw = raw.strip().replace(",", ".")
        return None if raw == "" else float(raw)

    data: dict = {"registration": registration}
    rich.print("[bold]Identificacao[/]")
    data["model"] = ask("Modelo (ex.: C172M)")
    engine = ask("Motor (piston/turboprop/jet)", default="piston")
    data["engine_type"] = engine
    category = ask("Categoria de minimos (A/B/C/D)", default="A")
    data["category"] = category.upper()

    rich.print("[bold]Velocidades e performance (kt / ft / fpm)[/]")
    data["vs_kt"] = ask_number("Vs (velocidade de perda)", "kt")
    data["vy_kt"] = ask_number("Vy (opcional)", "kt")
    data["vref_kt"] = ask_number("Vref de pouso (opcional)", "kt")
    data["service_ceiling_ft"] = ask_number("Teto de servico (opcional)", "ft")
    data["single_engine_ceiling_ft"] = ask_number(
        "Teto monomotor, bimotor (opcional)", "ft"
    )
    data["climb_rate_fpm"] = ask_number("Razao de subida (opcional)", "fpm")

    rich.print("[bold]Consumo e trecho[/]")
    fuel: dict = {
        "cruise_tas_kt": ask_number("TAS de cruzeiro", "kt"),
        "taxi_lph": ask_number("Consumo de taxi", "L/h"),
        "climb_lph": ask_number("Consumo de subida", "L/h"),
        "cruise_lph": ask_number("Consumo de cruzeiro", "L/h"),
        "descent_lph": ask_number("Consumo de descida", "L/h"),
        "climb_time_min": ask_number("Tempo medio de subida", "min"),
        "climb_distance_nm": ask_number("Distancia de subida", "NM"),
        "descent_time_min": ask_number("Tempo medio de descida", "min"),
        "descent_distance_nm": ask_number("Distancia de descida", "NM"),
        "taxi_time_min": ask_number("Tempo de taxi no solo", "min", default=8),
        "fuel_density_kg_per_l": ask_number(
            "Densidade do combustivel", "kg/L", default=0.71
        ),
    }
    data["fuel"] = fuel

    rich.print("[bold]Pesos e limites (kg / L)[/]")
    mtow = ask_number("MTOW", "kg")
    weights: dict = {
        "empty_kg": ask_number("Peso vazio", "kg"),
        "mtow_kg": mtow,
        "mlw_kg": ask_number("MLW", "kg", default=mtow),
        "mzfw_kg": ask_number("MZFW", "kg", default=mtow),
        "fuel_capacity_l": ask_number("Combustivel utilizavel", "L"),
    }
    data["weights"] = weights

    rich.print("[bold]Equipamentos[/]")
    equipment_raw = ask(
        "Equipamentos separados por virgula (ex.: GNSS, VOR, DME, Baro-VNAV)"
    )
    data["equipment"] = [
        item.strip().upper() for item in equipment_raw.split(",") if item.strip()
    ]

    try:
        aircraft = Aircraft.model_validate(data)
    except Exception as exc:  # pydantic ValidationError/ValueError de validadores
        rich.print(f"[red]cadastro invalido: {exc}[/]")
        raise typer.Exit(code=1)

    path = repo.save(aircraft)
    rich.print(
        f"[green]OK[/] {aircraft.registration} ({aircraft.model}) salvo em {path}"
    )


@aircraft_app.command("list")
def aircraft_list() -> None:
    repo = AircraftRepository()
    table = rich.table.Table("Matricula", "Modelo", "Cat.", "MTOW (kg)", "Comb. (L)")
    for aircraft in repo.list():
        table.add_row(
            aircraft.registration,
            aircraft.model,
            aircraft.category,
            str(aircraft.weights.mtow_kg),
            str(aircraft.weights.fuel_capacity_l),
        )
    rich.print(table)


@aircraft_app.command("show")
def aircraft_show(registration: str = typer.Argument(...)) -> None:
    repo = AircraftRepository()
    try:
        aircraft = repo.load(registration)
    except FileNotFoundError as exc:
        rich.print(f"[red]{exc}[/]")
        raise typer.Exit(code=1)
    rich.print(aircraft)

    # Balanceamento (Módulo 4): braços e envelope quando cadastrados
    if aircraft.arms:
        rich.print("\n[bold]Braços por estação (in)[/]")
        arms_table = rich.table.Table("Estação", "Braço (in)")
        for station, arm in aircraft.arms.items():
            if station.endswith("_seats"):
                continue  # capacidade, não braço
            arms_table.add_row(station, f"{arm}")
        rich.print(arms_table)
    if aircraft.cg_envelope:
        rich.print("[bold]Envelope de CG (kg × in)[/]")
        env_table = rich.table.Table("Peso (kg)", "CG (in)")
        for vertex in aircraft.cg_envelope:
            env_table.add_row(f"{vertex.get('weight_kg')}", f"{vertex.get('cg_in')}")
        rich.print(env_table)
    if not aircraft.arms or not aircraft.cg_envelope:
        rich.print(
            "[yellow]⚠ cadastro sem braços/envelope de balanceamento — "
            "cheque de CG não avaliado no plano[/]"
        )


# -- despacho ----------------------------------------------------------------


@app.command()
def plan(
    aircraft_registration: str = typer.Option(..., "--aircraft", help="Matricula cadastrada"),
    origin: str = typer.Option(..., "--from", help="ICAO origem"),
    destination: str = typer.Option(..., "--to", help="ICAO destino"),
    eobt: str = typer.Option(..., "--eobt", help="UTC 'AAAA-MM-DDTHH:MM'"),
    rules: str = typer.Option("vfr", "--rules", help="vfr | ifr"),
    period: str = typer.Option("day", "--period", help="day | night"),
    alternate: str = typer.Option(None, "--alternate", help="ICAO alternativa (IFR)"),
    pilot_kg: float = typer.Option(..., "--pilot", help="Peso do piloto (kg)"),
    pax: list[str] = typer.Option([], "--pax", help="Peso de cada passageiro (kg), repita a flag"),
    bag_kg: float = typer.Option(0, "--bag", help="Bagagem (kg)"),
    extra_fuel_l: float = typer.Option(0, "--extra", help="Combustivel EXTRA (L)"),
) -> None:
    """Planeja o voo: combustivel minimo RBAC 91, autonomia e pesos previstos."""
    repo = AircraftRepository()
    try:
        aircraft = repo.load(aircraft_registration)
    except FileNotFoundError as exc:
        rich.print(f"[red]{exc}[/]")
        raise typer.Exit(code=1)

    if rules == "ifr":
        missing = missing_for_ifr(aircraft)
        if missing:
            rich.print(
                f"[red]NO-GO IFR - equipamento minimo faltante em "
                f"{aircraft.registration}: {', '.join(missing)}[/]"
            )
            raise typer.Exit(code=3)

    # Sugestão automática de alternativa IFR quando não informada pelo piloto
    suggested_alternate: str | None = None
    if rules == "ifr" and not alternate:
        try:
            airports_repo = AirportsRepo()
            if airports_repo.stale_warning:
                rich.print(f"[yellow]{airports_repo.stale_warning}[/]")
            finder = AlternateFinder(airports_repo)
            candidate = finder.suggest(destination, aircraft)
            if candidate:
                alternate = candidate.airport.icao
                suggested_alternate = alternate
                rich.print(
                    f"[cyan]Alternativa sugerida automaticamente: "
                    f"{candidate.airport.icao} ({candidate.airport.name}) "
                    f"— {candidate.distance_nm:.0f} NM, IAP: {', '.join(candidate.iap_match)}[/]"
                )
            else:
                rich.print(
                    "[yellow]Nenhuma alternativa IFR elegível encontrada no raio. "
                    "Informe --alternate manualmente.[/]"
                )
        except Exception as exc:
            rich.print(f"[yellow]Busca de alternativa indisponível: {exc}[/]")

    flight = Flight(
        registration=aircraft.registration,
        origin=origin,
        destination=destination,
        alternate=alternate,
        eobt=dt.datetime.fromisoformat(eobt),
        rules=rules,  # type: ignore[arg-type]
        period=period,  # type: ignore[arg-type]
        pilot_kg=pilot_kg,
        pax_kg=[float(p) for p in pax],
        baggage_kg=bag_kg,
        extra_fuel_l=extra_fuel_l,
    )

    planner = FuelPlanner(aircraft, flight, extra_fuel_l=flight.extra_fuel_l)
    fuel_plan = planner.plan()
    block_l = planner.block_l(fuel_plan)
    endurance_min = planner.endurance_min(fuel_plan)

    burn_to_dest_l = fuel_plan.main_leg.total_l
    weights = compute_weights(aircraft, flight, block_l, burn_to_dest_l)

    density = aircraft.fuel.fuel_density_kg_per_l
    header = rich.table.Table("Item", "Valor")
    header.add_row("Aeronave", f"{aircraft.registration} ({aircraft.model})")
    header.add_row("Voo", f"{flight.origin} -> {flight.destination} | {flight.rules.upper()} {flight.period}")
    header.add_row("EOBT (UTC)", flight.eobt.strftime("%Y-%m-%d %H:%M"))
    if flight.alternate:
        label = "Alternativa (auto)" if suggested_alternate else "Alternativa"
        header.add_row(label, f"{flight.destination} -> {flight.alternate}")
    header.add_row("Distancia", f"{fuel_plan.main_leg.distance_nm:.0f} NM")
    header.add_row("EET", hhmm(fuel_plan.eet_min))
    header.add_row("Autonomia", hhmm(endurance_min))
    rich.print(header)

    fuel_table = rich.table.Table("Fase", "Combustivel (L)")
    fuel_table.add_row("Taxi", f"{fuel_plan.main_leg.taxi_l:.1f}")
    fuel_table.add_row("Subida", f"{fuel_plan.main_leg.climb_l:.1f}")
    fuel_table.add_row("Cruzeiro", f"{fuel_plan.main_leg.cruise_l:.1f}")
    fuel_table.add_row("Descida", f"{fuel_plan.main_leg.descent_l:.1f}")
    if fuel_plan.alternate_leg is not None:
        fuel_table.add_row(
            "Alternativa (ar)", f"{fuel_plan.alternate_leg.airborne_l:.1f}"
        )
    fuel_table.add_row(
        f"Reserva final ({fuel_plan.reserve_minutes} min)",
        f"{fuel_plan.reserve_l:.1f}",
    )
    if flight.rules == "ifr":
        fuel_table.add_row("Contingencia 10%", f"{fuel_plan.contingency_l:.1f}")
    fuel_table.add_row("[bold]Minimo[/]", f"[bold]{fuel_plan.minimum_l:.1f}[/]")
    if flight.extra_fuel_l:
        fuel_table.add_row("EXTRA (piloto)", f"{flight.extra_fuel_l:.1f}")
    fuel_table.add_row(
        "[bold]Total a decolar[/]",
        f"[bold]{block_l:.1f} L ({liters_to_kg(block_l, density):.1f} kg)[/]",
    )
    rich.print(fuel_table)

    weight_table = rich.table.Table("Peso", "Previsto (kg)", "Limite (kg)", "Margem (kg)", "Status")
    for check in weights.checks:
        status = "[green]OK[/]" if not check.exceeded else "[red]EXCEDIDO[/]"
        weight_table.add_row(
            check.label,
            f"{check.actual_kg:.1f}",
            f"{check.limit_kg:.0f}",
            f"{check.margin_kg:+.1f}",
            status,
        )
    rich.print(weight_table)

    # -- Peso e balanceamento (Módulo 4) ----------------------------------------
    from wb.services.planner import BalancePlanner
    from wb.models.balance import BalanceStatus

    balance = BalancePlanner().plan(
        aircraft, flight, block_l, burn_to_dest_l, weight_summary=weights
    )

    rich.print("\n[bold]Peso e balanceamento[/]")
    if balance.status == BalanceStatus.NO_ENVELOPE:
        for w in balance.warnings:
            rich.print(f"[yellow]⚠ {w}[/]")
        for r in balance.reasons:
            rich.print(f"[red]✗ {r}[/]")
    else:
        station_table = rich.table.Table("Estação", "Peso (kg)", "Braço (in)", "Momento (kg·in)")
        for s in balance.stations:
            station_table.add_row(s.label, f"{s.weight_kg:.1f}", f"{s.arm_in:.1f}", f"{s.moment_kg_in:.0f}")
        rich.print(station_table)

        phase_table = rich.table.Table("Fase", "Peso (kg)", "CG (in)", "Mín. diant. (in)", "Máx. tras. (in)", "Status")
        for p in balance.phases:
            inside = p.inside is not False
            status = "[green]OK[/]" if inside else "[red]FORA[/]"
            phase_table.add_row(
                p.phase,
                f"{p.weight_kg:.1f}",
                f"{p.cg_in:.2f}" if p.cg_in is not None else "—",
                f"{p.fwd_limit_in:.2f}" if p.fwd_limit_in is not None else "—",
                f"{p.aft_limit_in:.2f}" if p.aft_limit_in is not None else "—",
                status,
            )
        rich.print(phase_table)
        for r in balance.reasons:
            rich.print(f"[red]✗ {r}[/]")
        for s in balance.suggestions:
            rich.print(f"[cyan]→ sugestão: {s}[/]")

    if block_l > aircraft.weights.fuel_capacity_l:
        rich.print(
            f"[red]Total a decolar excede capacidade utilizavel "
            f"({aircraft.weights.fuel_capacity_l:.0f} L)[/]"
        )
        raise typer.Exit(code=1)
    if not weights.ok or balance.status in (BalanceStatus.OUT_FWD, BalanceStatus.OUT_AFT):
        raise typer.Exit(code=2)

    # -- Meteorologia (Módulo 3) ------------------------------------------------
    try:
        from weather.storage.repo import WeatherRepository
        from weather.services.vfr_checker import VfrChecker
        from weather.services.ifr_checker import IfrChecker
        from weather.services.metar_parser import decode_metar_text

        wx_repo = WeatherRepository()
        metar_orig = wx_repo.get_metar(origin)
        metar_dest = wx_repo.get_metar(destination)
        taf_dest = wx_repo.get_taf(destination)

        rich.print("\n[bold]Meteorologia[/]")
        rich.print("[yellow]⚠ Dados de protótipo — verificar REDEMET antes do voo[/]")

        if metar_orig:
            rich.print(f"\nMETAR {origin}: {metar_orig.raw}")
        if metar_dest:
            rich.print(f"METAR {destination}: {metar_dest.raw}")

        airports_repo2 = AirportsRepo()

        if rules == "vfr" and metar_dest:
            try:
                apt_dest = airports_repo2.get(destination)
                airspace = apt_dest.airspace_class
            except Exception:
                airspace = "D"
            vfr_checker = VfrChecker()
            result_vfr = vfr_checker.check_metar(metar_dest, period, airspace)  # type: ignore[arg-type]
            icon = {"GO": "🟢", "ATENÇÃO": "🟡", "NO-GO": "🔴"}.get(result_vfr.status.value, "⚪")
            rich.print(f"\n{icon} GO/NO-GO VFR {destination} [{airspace}]: [bold]{result_vfr.status.value}[/]")
            for r in result_vfr.reasons:
                rich.print(f"  ✗ {r}")
            for w in result_vfr.warnings:
                rich.print(f"  ⚠ {w}")

        if rules == "ifr" and taf_dest:
            eta = flight.eobt + dt.timedelta(minutes=fuel_plan.eet_min)
            if eta.tzinfo is None:
                eta = eta.replace(tzinfo=dt.timezone.utc)
            eta_from = eta - dt.timedelta(hours=1)
            eta_to = eta + dt.timedelta(hours=1)
            iap_minima = wx_repo.iap_minima_table()
            ifr_checker = IfrChecker(iap_minima)
            approaches = ifr_checker.check(destination, taf_dest, eta_from, eta_to, aircraft.category)
            if approaches:
                rich.print(f"\n[bold]Aproximações IFR — {destination}[/]")
                ap_table = rich.table.Table("Procedimento", "Status", "Teto TAF", "Vis TAF", "Mín. Teto", "Mín. Vis")
                _ap_icons = {"OPERÁVEL": "🟢", "MARGEM MENOR": "🟡", "NÃO RECOMENDADO": "🟠", "ABAIXO DOS MÍNIMOS": "🔴", "SEM DADOS": "⚪"}
                for ap in approaches:
                    ap_icon = _ap_icons.get(ap.status.value, "⚪")
                    ap_table.add_row(
                        ap.procedure,
                        f"{ap_icon} {ap.status.value}",
                        f"{ap.ceiling_ft} ft" if ap.ceiling_ft is not None else "—",
                        f"{ap.vis_m} m" if ap.vis_m is not None else "—",
                        f"{ap.min_ceiling_ft} ft" if ap.min_ceiling_ft is not None else "—",
                        f"{ap.min_vis_m} m" if ap.min_vis_m is not None else "—",
                    )
                rich.print(ap_table)
    except Exception as _wx_exc:
        rich.print(f"[yellow]Meteo indisponível: {_wx_exc}[/]")


@app.command()
def calibrate(
    aircraft_registration: str = typer.Option(..., "--aircraft", help="Matricula cadastrada"),
    origin: str = typer.Option(..., "--from", help="ICAO origem"),
    destination: str = typer.Option(..., "--to", help="ICAO destino"),
    eobt: str = typer.Option(..., "--eobt", help="UTC 'AAAA-MM-DDTHH:MM'"),
    rules: str = typer.Option("vfr", "--rules", help="vfr | ifr"),
    period: str = typer.Option("day", "--period", help="day | night"),
    alternate: str = typer.Option(None, "--alternate", help="ICAO alternativa (IFR)"),
    pilot_kg: float = typer.Option(80, "--pilot", help="Peso do piloto (kg)"),
    extra_fuel_l: float = typer.Option(0, "--extra", help="EXTRA considerado no planejado (L)"),
    observed_fuel_l: float = typer.Option(..., "--observed-fuel", help="Combustivel efetivamente embarcado no voo real (L)"),
    observed_eet: str = typer.Option(..., "--observed-eet", help="EET observado hh:mm"),
) -> None:
    """Compara o despacho planejado com um voo real (combustivel e EET)."""
    repo = AircraftRepository()
    try:
        aircraft = repo.load(aircraft_registration)
    except FileNotFoundError as exc:
        rich.print(f"[red]{exc}[/]")
        raise typer.Exit(code=1)

    flight = Flight(
        registration=aircraft.registration,
        origin=origin,
        destination=destination,
        alternate=alternate,
        eobt=dt.datetime.fromisoformat(eobt),
        rules=rules,  # type: ignore[arg-type]
        period=period,  # type: ignore[arg-type]
        pilot_kg=pilot_kg,
        pax_kg=[],
        baggage_kg=0,
        extra_fuel_l=extra_fuel_l,
    )

    planner = FuelPlanner(aircraft, flight, extra_fuel_l=flight.extra_fuel_l)
    fuel_plan = planner.plan()
    result = run_calibration(
        planned_block_l=planner.block_l(fuel_plan),
        planned_eet_min=fuel_plan.eet_min,
        observed_block_l=observed_fuel_l,
        observed_eet_min=parse_hhmm(observed_eet),
    )

    table = rich.table.Table("Grandeza", "Planejado", "Observado", "Desvio", "Status")
    table.add_row(
        "Combustivel a decolar (L)",
        f"{result.planned_block_l:.1f}",
        f"{result.observed_block_l:.1f}",
        f"{result.fuel_delta_l:+.1f} ({result.fuel_delta_pct:+.1f}%)",
        "OK" if abs(result.fuel_delta_pct) <= 10 else "FORA",
    )
    table.add_row(
        "EET",
        hhmm(result.planned_eet_min),
        hhmm(result.observed_eet_min),
        f"{result.eet_delta_min:+.1f} min",
        "OK" if abs(result.eet_delta_min) <= 5 else "FORA",
    )
    rich.print(table)

    if not result.within_tolerance:
        rich.print(
            "[red]desvio acima da tolerancia (+-10% combustivel, +-5 min EET); "
            "ajuste o cadastro conforme docs/dispatch/dispatch-calibracao.md[/]"
        )
        raise typer.Exit(code=4)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
