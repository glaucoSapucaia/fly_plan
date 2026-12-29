"""CLI do módulo weather — comandos: weather metar, weather taf, weather check."""
from __future__ import annotations

import datetime as dt

import rich
import rich.table
import typer

from weather.storage.repo import WeatherRepository
from weather.services.metar_parser import decode_metar_text
from weather.services.taf_parser import decode_taf_text
from weather.services.vfr_checker import VfrChecker
from weather.services.ifr_checker import IfrChecker

weather_app = typer.Typer(
    name="weather",
    help="Meteorologia: METAR, TAF e GO/NO-GO.",
    no_args_is_help=True,
)

_PROTOTYPE_WARNING = "[yellow]⚠ Dados de protótipo — verificar REDEMET antes do voo[/]"

_STATUS_ICON = {
    "GO": "🟢",
    "ATENÇÃO": "🟡",
    "NO-GO": "🔴",
    "OPERÁVEL": "🟢",
    "MARGEM MENOR": "🟡",
    "NÃO RECOMENDADO": "🟠",
    "ABAIXO DOS MÍNIMOS": "🔴",
    "SEM DADOS": "⚪",
}


@weather_app.command("metar")
def cmd_metar(icao: str = typer.Argument(..., help="Código ICAO do aeródromo")) -> None:
    """Exibe METAR atual (ou amostra) do aeródromo com decodificação em claro."""
    repo = WeatherRepository()
    metar = repo.get_metar(icao.upper())
    if metar is None:
        rich.print(f"[yellow]Sem METAR disponível para {icao.upper()} no banco de dados de protótipo.[/]")
        raise typer.Exit(code=1)

    rich.print(f"\n[bold]METAR {metar.station}[/]")
    rich.print(f"  Raw: {metar.raw}")
    rich.print()
    rich.print(decode_metar_text(metar))
    rich.print()
    rich.print(_PROTOTYPE_WARNING)


@weather_app.command("taf")
def cmd_taf(icao: str = typer.Argument(..., help="Código ICAO do aeródromo")) -> None:
    """Exibe TAF vigente (ou amostra) com grupos decodificados em claro."""
    repo = WeatherRepository()
    taf = repo.get_taf(icao.upper())
    if taf is None:
        rich.print(f"[yellow]Sem TAF disponível para {icao.upper()} no banco de dados de protótipo.[/]")
        raise typer.Exit(code=1)

    rich.print(f"\n[bold]TAF {taf.station}[/]")
    rich.print(f"  Raw: {taf.raw}")
    rich.print()
    rich.print(decode_taf_text(taf))
    rich.print()
    rich.print(_PROTOTYPE_WARNING)


@weather_app.command("check")
def cmd_check(
    aircraft_registration: str = typer.Option(..., "--aircraft", help="Matrícula cadastrada"),
    origin: str = typer.Option(..., "--from", help="ICAO origem"),
    destination: str = typer.Option(..., "--to", help="ICAO destino"),
    eobt: str = typer.Option(..., "--eobt", help="UTC 'AAAA-MM-DDTHH:MM'"),
    rules: str = typer.Option("vfr", "--rules", help="vfr | ifr"),
    period: str = typer.Option("day", "--period", help="day | night"),
) -> None:
    """GO/NO-GO VFR ou viabilidade de aproximações IFR baseado em METAR/TAF."""
    from dispatch.storage.repo import AircraftRepository
    from airports.storage.repo import AirportRepository

    ac_repo = AircraftRepository()
    try:
        aircraft = ac_repo.load(aircraft_registration)
    except FileNotFoundError as exc:
        rich.print(f"[red]{exc}[/]")
        raise typer.Exit(code=1)

    airports_repo = AirportRepository()
    wx_repo = WeatherRepository()

    eobt_dt = dt.datetime.fromisoformat(eobt)
    if eobt_dt.tzinfo is None:
        eobt_dt = eobt_dt.replace(tzinfo=dt.timezone.utc)

    # Estimar EET a partir do TAS e distância (simplificado)
    try:
        from dispatch.services.geometry import distance_nm
        from airports.storage.repo import UnknownAirport
        orig_apt = airports_repo.get(origin.upper())
        dest_apt = airports_repo.get(destination.upper())
        dist = distance_nm(orig_apt.lat, orig_apt.lon, dest_apt.lat, dest_apt.lon)
        eet_min = (dist / aircraft.fuel.cruise_tas_kt) * 60
    except Exception:
        eet_min = 60.0  # fallback 1h

    eta = eobt_dt + dt.timedelta(minutes=eet_min)

    rich.print(f"\n[bold]Check meteo — {origin.upper()} → {destination.upper()} | {rules.upper()} {period}[/]")
    rich.print(f"  EOBT: {eobt_dt.strftime('%Y-%m-%d %H:%MZ')}  |  ETA estimada: {eta.strftime('%H:%MZ')}  |  EET: {eet_min:.0f} min")
    rich.print()
    rich.print(_PROTOTYPE_WARNING)
    rich.print()

    # --- METAR origem ---
    metar_orig = wx_repo.get_metar(origin.upper())
    if metar_orig:
        rich.print(f"[bold]METAR {origin.upper()}[/]  {metar_orig.raw}")
    else:
        rich.print(f"[yellow]Sem METAR para {origin.upper()}[/]")

    # --- METAR destino ---
    metar_dest = wx_repo.get_metar(destination.upper())
    if metar_dest:
        rich.print(f"[bold]METAR {destination.upper()}[/]  {metar_dest.raw}")
    rich.print()

    # --- GO/NO-GO VFR (origem + destino) ---
    if rules == "vfr":
        rich.print("[bold]GO/NO-GO VFR[/]")
        vfr = VfrChecker()

        for label, icao, metar in [
            ("Origem", origin.upper(), metar_orig),
            ("Destino", destination.upper(), metar_dest),
        ]:
            if metar is None:
                rich.print(f"  {label} ({icao}): [yellow]sem METAR — não avaliado[/]")
                continue
            try:
                apt = airports_repo.get(icao)
                airspace = apt.airspace_class
            except Exception:
                airspace = "D"
            result = vfr.check_metar(metar, period, airspace)  # type: ignore[arg-type]
            icon = _STATUS_ICON.get(result.status.value, "⚪")
            rich.print(f"  {label} ({icao}) [{airspace}]: {icon} [bold]{result.status.value}[/]")
            for r in result.reasons:
                rich.print(f"    ✗ {r}")
            for w in result.warnings:
                rich.print(f"    ⚠ {w}")

    # --- Viabilidade IFR ---
    if rules == "ifr":
        rich.print("[bold]Viabilidade de aproximação IFR — destino[/]")
        taf_dest = wx_repo.get_taf(destination.upper())
        if taf_dest is None:
            rich.print(f"  [yellow]Sem TAF para {destination.upper()} — não avaliado[/]")
        else:
            eta_from = eta - dt.timedelta(hours=1)
            eta_to = eta + dt.timedelta(hours=1)
            iap_minima = wx_repo.iap_minima_table()
            checker = IfrChecker(iap_minima)
            approaches = checker.check(destination.upper(), taf_dest, eta_from, eta_to, aircraft.category)

            table = rich.table.Table(
                "Procedimento", "Status", "Teto TAF", "Vis TAF", "Mín. Teto", "Mín. Vis", "Margem Teto", "Margem Vis"
            )
            for ap in approaches:
                icon = _STATUS_ICON.get(ap.status.value, "⚪")
                table.add_row(
                    ap.procedure,
                    f"{icon} {ap.status.value}",
                    f"{ap.ceiling_ft} ft" if ap.ceiling_ft is not None else "—",
                    f"{ap.vis_m} m" if ap.vis_m is not None else "—",
                    f"{ap.min_ceiling_ft} ft" if ap.min_ceiling_ft is not None else "—",
                    f"{ap.min_vis_m} m" if ap.min_vis_m is not None else "—",
                    f"{ap.margin_ceiling_pct:+.0f}%" if ap.margin_ceiling_pct is not None else "—",
                    f"{ap.margin_vis_pct:+.0f}%" if ap.margin_vis_pct is not None else "—",
                )
            rich.print(table)
            if approaches:
                for ap in approaches:
                    if ap.note:
                        rich.print(f"  {ap.procedure}: {ap.note}")
