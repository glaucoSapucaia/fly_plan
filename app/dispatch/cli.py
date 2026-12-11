from __future__ import annotations

import datetime as dt

import rich.table
import typer

from dispatch.models.aircraft import Aircraft
from dispatch.models.flight import Flight
from dispatch.services.fuel import FuelPlanner
from dispatch.services.units import hhmm, liters_to_kg
from dispatch.services.weights import compute_weights
from dispatch.storage.repo import AircraftRepository

app = typer.Typer(
    help="flyplan - planejamento de voo (Modulo 1: combustivel minimo).",
    no_args_is_help=True,
)
aircraft_app = typer.Typer(no_args_is_help=True)
app.add_typer(aircraft_app, name="aircraft")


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
        header.add_row("Alternativa", f"{flight.destination} -> {flight.alternate}")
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

    if block_l > aircraft.weights.fuel_capacity_l:
        rich.print(
            f"[red]Total a decolar excede capacidade utilizavel "
            f"({aircraft.weights.fuel_capacity_l:.0f} L)[/]"
        )
        raise typer.Exit(code=1)
    if not weights.ok:
        raise typer.Exit(code=2)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
