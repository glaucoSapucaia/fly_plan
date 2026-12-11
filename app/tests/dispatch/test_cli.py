from typer.testing import CliRunner

from dispatch.cli import app

runner = CliRunner()


def test_aircraft_list_shows_seed() -> None:
    result = runner.invoke(app, ["aircraft", "list"])
    assert result.exit_code == 0
    assert "PR-ABC" in result.stdout


def test_flight_plan_output() -> None:
    result = runner.invoke(
        app,
        [
            "plan",
            "--aircraft", "PR-ABC",
            "--from", "SBSP",
            "--to", "SBRJ",
            "--eobt", "2026-12-11T12:00",
            "--rules", "vfr",
            "--period", "day",
            "--pilot", "80",
            "--pax", "75",
            "--bag", "10",
        ],
    )
    assert result.exit_code == 0, result.stdout
    assert "Minimo" in result.stdout
    assert "Reserva final (30 min)" in result.stdout


def test_flight_plan_ifr_requires_alternate() -> None:
    result = runner.invoke(
        app,
        [
            "plan",
            "--aircraft", "PR-ABC",
            "--from", "SBSP",
            "--to", "SBRJ",
            "--eobt", "2026-12-11T12:00",
            "--rules", "ifr",
            "--period", "day",
            "--pilot", "80",
        ],
    )
    assert result.exit_code != 0
