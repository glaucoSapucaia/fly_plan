from __future__ import annotations

"""CLI do módulo airports: flyplan airport show / airport check."""

from typing import Annotated

import rich
import rich.table
import typer

from airports.models.runway_check import CheckStatus
from airports.services.alternate import AlternateFinder
from airports.services.runway import RunwayChecker
from airports.storage.repo import AirportRepository, UnknownAirport
from dispatch.storage.repo import AircraftRepository

airport_app = typer.Typer(
    name="airport",
    help="Consulta e checagem de aeródromos (base ROTAER).",
    no_args_is_help=True,
)

_STATUS_COLOR = {
    CheckStatus.OK: "green",
    CheckStatus.CAUTION: "yellow",
    CheckStatus.IMPERATIVE: "red",
    CheckStatus.SKIPPED: "dim",
}


@airport_app.command("show")
def airport_show(
    icao: Annotated[str, typer.Argument(help="Código ICAO do aeródromo (ex.: SBSP)")],
) -> None:
    """Exibe os dados ROTAER de um aeródromo."""
    repo = AirportRepository()
    if repo.stale_warning:
        rich.print(f"[yellow]{repo.stale_warning}[/]")

    try:
        airport = repo.get(icao)
    except UnknownAirport as exc:
        rich.print(f"[red]{exc}[/]")
        raise typer.Exit(code=1)

    # Cabeçalho
    info = rich.table.Table("Campo", "Valor", show_header=False)
    info.add_row("ICAO", airport.icao)
    info.add_row("Nome", airport.name)
    info.add_row("Cidade/UF", f"{airport.city} / {airport.uf}")
    info.add_row("Coordenadas", f"{airport.lat:.4f}  {airport.lon:.4f}")
    info.add_row("Elevação", f"{airport.elevation_ft:.0f} ft")
    info.add_row("Combustível", "Sim" if airport.has_fuel else "Não")
    info.add_row("Balizamento", "Sim" if airport.has_lighting else "Não")
    info.add_row("Horário", airport.operating_hours or "—")
    info.add_row("IAP disponíveis", ", ".join(airport.iap_available) or "—")
    info.add_row("Serviços", ", ".join(airport.services) or "—")
    info.add_row("Ciclo AIRAC", airport.airac_cycle)
    rich.print(info)

    # Pistas
    if airport.runways:
        rwy_table = rich.table.Table(
            "Pista", "LDA (m)", "TODA (m)", "Largura (m)", "PCN", "Superfície"
        )
        for rwy in airport.runways:
            rwy_table.add_row(
                rwy.designator,
                f"{rwy.lda_m:.0f}",
                f"{rwy.toda_m:.0f}" if rwy.toda_m else "—",
                f"{rwy.width_m:.0f}",
                str(rwy.pcn) if rwy.pcn is not None else "—",
                rwy.surface,
            )
        rich.print(rwy_table)
    else:
        rich.print("[dim]Sem dados de pista publicados.[/]")

    rich.print(f"[dim]{repo.cycle_info()}[/]")


@airport_app.command("check")
def airport_check(
    icao: Annotated[str, typer.Argument(help="Código ICAO do aeródromo")],
    aircraft_registration: str = typer.Option(..., "--aircraft", help="Matrícula cadastrada"),
    condition: str = typer.Option("dry", "--condition", help="dry | wet | grass"),
    landing_weight: float = typer.Option(
        None, "--landing-weight", help="Peso de pouso (kg). Default: MTOW da aeronave."
    ),
) -> None:
    """Checa se uma pista é operável para a aeronave no peso e condição informados."""
    airports_repo = AirportRepository()
    if airports_repo.stale_warning:
        rich.print(f"[yellow]{airports_repo.stale_warning}[/]")

    aircraft_repo = AircraftRepository()

    try:
        airport = airports_repo.get(icao)
    except UnknownAirport as exc:
        rich.print(f"[red]{exc}[/]")
        raise typer.Exit(code=1)

    try:
        aircraft = aircraft_repo.load(aircraft_registration)
    except FileNotFoundError as exc:
        rich.print(f"[red]{exc}[/]")
        raise typer.Exit(code=1)

    if condition not in ("dry", "wet", "grass"):
        rich.print("[red]--condition deve ser dry, wet ou grass[/]")
        raise typer.Exit(code=1)

    checker = RunwayChecker(aircraft, landing_weight_kg=landing_weight)

    rich.print(
        f"\n[bold]Checagem de pista — {airport.icao} ({airport.name}) | "
        f"{aircraft.registration} ({aircraft.model}) | condição: {condition}[/]\n"
    )

    any_imperative = False
    for rwy in airport.runways:
        result = checker.check(airport.icao, rwy, condition=condition)  # type: ignore[arg-type]
        overall_color = _STATUS_COLOR[result.overall]

        rwy_table = rich.table.Table(
            "Item", "Real", "Requerido", "Margem", "Status",
            title=f"Pista {rwy.designator}",
            title_style=overall_color,
        )
        for item in result.items:
            color = _STATUS_COLOR[item.status]
            actual_str = f"{item.actual}" if item.actual is not None else "—"
            req_str = f"{item.required}" if item.required is not None else "—"
            margin_str = f"{item.margin_pct:+.1f}%" if item.margin_pct is not None else "—"
            rwy_table.add_row(
                item.item,
                actual_str,
                req_str,
                margin_str,
                f"[{color}]{item.status.value}[/]",
            )
        rich.print(rwy_table)

        if result.overall == CheckStatus.IMPERATIVE:
            any_imperative = True
        for item in result.items:
            if item.note:
                rich.print(f"  [dim]{item.item}: {item.note}[/]")

    rich.print(f"\n[dim]{airports_repo.cycle_info()}[/]")

    if any_imperative:
        raise typer.Exit(code=2)


@airport_app.command("alternates")
def airport_alternates(
    icao: Annotated[str, typer.Argument(help="ICAO do aeródromo de destino")],
    aircraft_registration: str = typer.Option(..., "--aircraft", help="Matrícula cadastrada"),
    landing_weight: float = typer.Option(None, "--landing-weight", help="Peso de pouso (kg)"),
) -> None:
    """Lista alternativas IFR elegíveis a partir de um destino."""
    airports_repo = AirportRepository()
    if airports_repo.stale_warning:
        rich.print(f"[yellow]{airports_repo.stale_warning}[/]")

    aircraft_repo = AircraftRepository()

    try:
        aircraft = aircraft_repo.load(aircraft_registration)
    except FileNotFoundError as exc:
        rich.print(f"[red]{exc}[/]")
        raise typer.Exit(code=1)

    finder = AlternateFinder(airports_repo)
    candidates = finder.find(icao, aircraft, landing_weight_kg=landing_weight)

    if not candidates:
        rich.print(f"[yellow]Nenhuma alternativa IFR elegível encontrada no raio a partir de {icao}.[/]")
        return

    table = rich.table.Table("ICAO", "Nome", "Distância (NM)", "IAP", "Pista OK")
    for c in candidates:
        table.add_row(
            c.airport.icao,
            c.airport.name,
            f"{c.distance_nm:.0f}",
            ", ".join(c.iap_match),
            "✓" if c.runway_ok else "⚠",
        )
    rich.print(table)
    rich.print(f"[dim]{airports_repo.cycle_info()}[/]")
