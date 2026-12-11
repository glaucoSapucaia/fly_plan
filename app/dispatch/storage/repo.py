from __future__ import annotations

import json
from pathlib import Path

from dispatch.models.aircraft import Aircraft

_APP_DIR = Path(__file__).resolve().parents[2]  # app/
AIRCRAFT_DIR = _APP_DIR / "data" / "aircraft"


class AircraftRepository:
    """Cadastro de aeronaves persistido em JSON, um arquivo por matricula."""

    def __init__(self, directory: Path | None = None):
        self.directory = directory if directory is not None else AIRCRAFT_DIR
        self.directory.mkdir(parents=True, exist_ok=True)

    def _path(self, registration: str) -> Path:
        filename = f"{registration.upper().replace(' ', '-')}.json"
        return self.directory / filename

    def save(self, aircraft: Aircraft) -> Path:
        path = self._path(aircraft.registration)
        path.write_text(
            aircraft.model_dump_json(indent=2), encoding="utf-8"
        )
        return path

    def load(self, registration: str) -> Aircraft:
        path = self._path(registration)
        if not path.exists():
            raise FileNotFoundError(
                f"matricula {registration.upper()} nao cadastrada; "
                "use 'flyplan aircraft seed' ou 'flyplan aircraft add'"
            )
        return Aircraft.model_validate_json(path.read_text(encoding="utf-8"))

    def list(self) -> list[Aircraft]:
        aircraft = [
            self.load(path.stem)
            for path in sorted(self.directory.glob("*.json"))
        ]
        return aircraft
