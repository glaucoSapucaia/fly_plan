"""WeatherRepository: carrega METAR/TAF samples e tabela de mínimos IAP."""
from __future__ import annotations

import json
import os
from pathlib import Path

from weather.models.metar import ParsedMetar
from weather.models.taf import ParsedTaf
from weather.services.metar_parser import parse_metar
from weather.services.taf_parser import parse_taf


_DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "weather"
_ENV = "FLYPLAN_WEATHER_DIR"


class WeatherRepository:
    """Acesso aos dados meteorológicos hard-coded (amostras e mínimos IAP)."""

    def __init__(self, data_dir: Path | None = None) -> None:
        if data_dir is not None:
            self._data_dir = data_dir
        elif _ENV in os.environ:
            self._data_dir = Path(os.environ[_ENV])
        else:
            self._data_dir = _DEFAULT_DATA_DIR

        self._metar_samples: dict[str, str] | None = None
        self._taf_samples: dict[str, str] | None = None
        self._iap_minima: dict | None = None

    # ------------------------------------------------------------------
    # Carregamento lazy

    def _load_metar_samples(self) -> dict[str, str]:
        if self._metar_samples is None:
            path = self._data_dir / "metar_samples.json"
            if path.exists():
                with open(path, encoding="utf-8") as f:
                    self._metar_samples = json.load(f)
            else:
                self._metar_samples = {}
        return self._metar_samples

    def _load_taf_samples(self) -> dict[str, str]:
        if self._taf_samples is None:
            path = self._data_dir / "taf_samples.json"
            if path.exists():
                with open(path, encoding="utf-8") as f:
                    self._taf_samples = json.load(f)
            else:
                self._taf_samples = {}
        return self._taf_samples

    def _load_iap_minima(self) -> dict:
        if self._iap_minima is None:
            path = self._data_dir / "iap_minima.json"
            if path.exists():
                with open(path, encoding="utf-8") as f:
                    self._iap_minima = json.load(f)
            else:
                self._iap_minima = {}
        return self._iap_minima

    # ------------------------------------------------------------------
    # API pública

    def get_metar(self, icao: str) -> ParsedMetar | None:
        """Retorna METAR parseado do sample ou None se não disponível."""
        samples = self._load_metar_samples()
        raw = samples.get(icao.upper())
        if raw is None:
            return None
        return parse_metar(raw)

    def get_taf(self, icao: str) -> ParsedTaf | None:
        """Retorna TAF parseado do sample ou None se não disponível."""
        samples = self._load_taf_samples()
        raw = samples.get(icao.upper())
        if raw is None:
            return None
        return parse_taf(raw)

    def get_iap_minima(self, icao: str) -> dict:
        """Retorna dict de mínimos IAP do aeródromo ou {} se não cadastrado."""
        minima = self._load_iap_minima()
        return minima.get(icao.upper(), {})

    def iap_minima_table(self) -> dict:
        """Retorna a tabela completa de mínimos IAP, chaveada por ICAO.

        É este formato (e não o subdicionário de um aeródromo) que o
        ``IfrChecker`` espera receber, pois ele resolve o aeródromo pela
        chave ICAO internamente.
        """
        return self._load_iap_minima()

    def available_metars(self) -> list[str]:
        """Lista ICAOs com METAR disponível."""
        return list(self._load_metar_samples().keys())

    def available_tafs(self) -> list[str]:
        """Lista ICAOs com TAF disponível."""
        return list(self._load_taf_samples().keys())
