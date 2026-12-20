from __future__ import annotations

"""AirportRepository: leitura da base ROTAER por ciclo AIRAC."""

import datetime as dt
import os
from pathlib import Path

from airports.models.airport import Airport, AirportDatabase

_DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "airports"
_CYCLE_ENV = "FLYPLAN_AIRPORTS_DIR"


class UnknownAirport(KeyError):
    pass


class AirportRepository:
    """Carrega e indexa o arquivo rotaer_<CICLO>.json.

    Escolhe automaticamente o arquivo mais recente na pasta.
    Se a base estiver vencida, prossegue mas registra aviso acessível
    via `self.stale_warning`.
    """

    def __init__(self, data_dir: Path | None = None) -> None:
        env_dir = os.environ.get(_CYCLE_ENV, "").strip()
        if env_dir:
            self.directory = Path(env_dir)
        elif data_dir is not None:
            self.directory = data_dir
        else:
            self.directory = _DEFAULT_DATA_DIR
        self._db: AirportDatabase | None = None
        self._index: dict[str, Airport] = {}
        self.stale_warning: str | None = None
        self._load()

    # -- internals -----------------------------------------------------------

    def _latest_file(self) -> Path:
        candidates = sorted(self.directory.glob("rotaer_*.json"))
        if not candidates:
            raise FileNotFoundError(
                f"Nenhum arquivo rotaer_*.json encontrado em {self.directory}"
            )
        return candidates[-1]

    def _load(self) -> None:
        path = self._latest_file()
        self._db = AirportDatabase.model_validate_json(path.read_text(encoding="utf-8"))
        self._index = {a.icao: a for a in self._db.airports}

        if not self._db.is_current():
            expiry = self._db.expiry().strftime("%d/%m/%Y")
            self._stale_warning = (
                f"⚠ ROTAER desatualizado — ciclo {self._db.airac_cycle} "
                f"válido até {expiry}. Dados podem não refletir alterações recentes."
            )
            self.stale_warning = self._stale_warning

    # -- public API ----------------------------------------------------------

    @property
    def db(self) -> AirportDatabase:
        assert self._db is not None
        return self._db

    def get(self, icao: str) -> Airport:
        key = icao.strip().upper()
        try:
            return self._index[key]
        except KeyError as exc:
            raise UnknownAirport(
                f"Aeródromo {icao} não consta na base ROTAER (ciclo {self.db.airac_cycle}). "
                "Consulte o AISWEB para aeródromos não listados."
            ) from exc

    def list_all(self) -> list[Airport]:
        return list(self._index.values())

    def search(self, term: str) -> list[Airport]:
        """Busca por ICAO, nome ou cidade (case-insensitive)."""
        t = term.strip().lower()
        return [
            a for a in self._index.values()
            if t in a.icao.lower() or t in a.name.lower() or t in a.city.lower()
        ]

    def cycle_info(self) -> str:
        return (
            f"ROTAER ciclo {self.db.airac_cycle} | "
            f"vigência {self.db.airac_effective_date} a {self.db.airac_expiry_date} | "
            f"{len(self._index)} aeródromos"
        )
