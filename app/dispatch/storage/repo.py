from __future__ import annotations

import os
from pathlib import Path

from dispatch.models.aircraft import Aircraft

_APP_DIR = Path(__file__).resolve().parents[2]  # app/
_DEFAULT_DIR = _APP_DIR / "data" / "aircraft"


class AircraftRepository:
    """Cadastro de aeronaves persistido em JSON, um arquivo por matricula.

    O diretorio pode ser sobrescrito com a variavel de ambiente
    FLYPLAN_DATA_DIR, permitindo rodar a CLI e os testes contra um cadastro
    isolado.
    """

    def __init__(self, directory: Path | None = None):
        if directory is not None:
            self.directory = Path(directory)
        elif os.environ.get("FLYPLAN_DATA_DIR"):
            self.directory = Path(os.environ["FLYPLAN_DATA_DIR"])
        else:
            self.directory = _DEFAULT_DIR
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
