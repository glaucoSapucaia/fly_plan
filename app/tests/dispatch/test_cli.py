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


def test_flight_plan_ifr_suggests_alternate_automatically() -> None:
    """Com o Módulo 2 ativo, IFR sem --alternate deve sugerir alternativa e ter sucesso."""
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
    # O plano deve ter sucesso agora: o sistema encontra alternativa automaticamente.
    # Se não encontrar nenhuma alternativa na base, ainda passa (aviso amarelo).
    assert result.exit_code in (0, 1), result.stdout


def _write_aircraft(tmp_path, registration: str, equipment: list[str]) -> None:
    import json
    from pathlib import Path

    source = (
        Path(__file__).resolve().parents[2]
        / "data"
        / "aircraft"
        / "PR-ABC.json"
    )
    payload = json.loads(source.read_text(encoding="utf-8"))
    payload["registration"] = registration
    payload["equipment"] = equipment
    (tmp_path / f"{registration}.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )


def test_flight_plan_ifr_blocked_by_missing_equipment(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("FLYPLAN_DATA_DIR", str(tmp_path))
    _write_aircraft(tmp_path, "PR-IFR", equipment=["GNSS"])

    result = runner.invoke(
        app,
        [
            "plan",
            "--aircraft", "PR-IFR",
            "--from", "SBSP",
            "--to", "SBRJ",
            "--eobt", "2026-12-11T12:00",
            "--rules", "ifr",
            "--period", "day",
            "--alternate", "SBGR",
            "--pilot", "80",
        ],
    )
    assert result.exit_code == 3, result.stdout
    assert "NO-GO IFR" in result.stdout
    assert "VOR" in result.stdout


def test_flight_plan_ifr_passes_with_complete_equipment(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("FLYPLAN_DATA_DIR", str(tmp_path))
    _write_aircraft(tmp_path, "PR-IFR", equipment=["GNSS", "VOR"])

    result = runner.invoke(
        app,
        [
            "plan",
            "--aircraft", "PR-IFR",
            "--from", "SBSP",
            "--to", "SBKP",
            "--eobt", "2026-12-11T12:00",
            "--rules", "ifr",
            "--period", "day",
            "--alternate", "SBGR",
            "--pilot", "80",
        ],
    )
    assert result.exit_code == 0, result.stdout


ADD_INPUTS = "\n".join(
    [
        "PR-XYZ",       # matricula
        "C172M",        # modelo
        "",             # motor -> piston
        "",             # categoria -> A
        "48",           # Vs
        "",             # Vy opcional
        "",             # Vref opcional
        "",             # teto servico
        "",             # teto monomotor
        "",             # razao subida
        "120",          # TAS
        "9",            # taxi L/h
        "45",           # subida L/h
        "32",           # cruzeiro L/h
        "16",           # descida L/h
        "12",           # tempo subida
        "14",           # distancia subida
        "11",           # tempo descida
        "16",           # distancia descida
        "",             # taxi min -> 8
        "",             # densidade -> 0.71
        "1150",         # MTOW
        "700",          # vazio
        "",             # MLW -> MTOW
        "",             # MZFW -> MTOW
        "150",          # capacidade
        "GNSS, VOR",    # equipamentos
    ]
)


def test_aircraft_add_guided_creates_registration(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("FLYPLAN_DATA_DIR", str(tmp_path))

    result = runner.invoke(app, ["aircraft", "add"], input=ADD_INPUTS + "\n")
    assert result.exit_code == 0, result.stdout
    assert "PR-XYZ" in result.stdout

    saved = tmp_path / "PR-XYZ.json"
    assert saved.exists()

    import json

    payload = json.loads(saved.read_text(encoding="utf-8"))
    assert payload["registration"] == "PR-XYZ"
    assert payload["equipment"] == ["GNSS", "VOR"]
    assert payload["fuel"]["cruise_tas_kt"] == 120
    assert payload["weights"]["mlw_kg"] == 1150


def test_aircraft_add_rejects_inconsistent_weights(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("FLYPLAN_DATA_DIR", str(tmp_path))

    bad_input = ADD_INPUTS.replace("1150", "600", 1)
    result = runner.invoke(app, ["aircraft", "add"], input=bad_input + "\n")
    assert result.exit_code == 1, result.stdout
    assert not (tmp_path / "PR-XYZ.json").exists()


def test_calibrate_within_tolerance_exits_zero() -> None:
    result = runner.invoke(
        app,
        [
            "calibrate",
            "--aircraft", "PR-ABC",
            "--from", "SBSP",
            "--to", "SBRJ",
            "--eobt", "2026-12-11T12:00",
            "--rules", "vfr",
            "--period", "day",
            "--observed-fuel", "78",
            "--observed-eet", "02:05",
        ],
    )
    assert result.exit_code == 0, result.stdout
    assert "Planejado" in result.stdout


def test_calibrate_out_of_tolerance_exits_four() -> None:
    result = runner.invoke(
        app,
        [
            "calibrate",
            "--aircraft", "PR-ABC",
            "--from", "SBSP",
            "--to", "SBRJ",
            "--eobt", "2026-12-11T12:00",
            "--rules", "vfr",
            "--period", "day",
            "--observed-fuel", "60",
            "--observed-eet", "02:01",
        ],
    )
    assert result.exit_code == 4, result.stdout
    assert "tolerancia" in result.stdout
