from __future__ import annotations

"""
Seed minima de aerodromos com coordenadas para calculo de distancia.

Na Fase 1 (Modulo 2) esta base sera substituida pela base ROTAER/AIP por
ciclo AIRAC. Aqui ha apenas o suficiente para despachar os trechos de teste
e desenvolvimento. Aerodromo ausente gera erro claro.
"""

from dataclasses import dataclass


class UnknownAirport(KeyError):
    pass


@dataclass(frozen=True)
class Airport:
    icao: str
    name: str
    lat: float
    lon: float


AIRPORTS: dict[str, Airport] = {
    a.icao: a
    for a in [
        Airport("SBSP", "Congonhas", -23.6266, -46.6554),
        Airport("SBKP", "Viracopos/Campinas", -23.0074, -47.1345),
        Airport("SBGR", "Guarulhos", -23.4356, -46.4731),
        Airport("SBGL", "Galeao/Rio", -22.8100, -43.2506),
        Airport("SBRJ", "Santos Dumont/Rio", -22.9105, -43.1631),
        Airport("SBCF", "Confins/Belo Horizonte", -19.6244, -43.9719),
        Airport("SBRP", "Ribeirao Preto", -21.1346, -47.5478),
        Airport("SBPS", "Porto Seguro", -16.4385, -39.0808),
        Airport("SBUL", "Uberlandia", -18.8828, -48.2259),
        Airport("SBFI", "Foz do Iguacu", -25.5289, -54.5356),
    ]
}


def airport_position(icao: str) -> Airport:
    try:
        return AIRPORTS[icao.strip().upper()]
    except KeyError as exc:
        raise UnknownAirport(
            f"aerodromo {icao} nao consta na base local; "
            "base completa (ROTAER) chega no Modulo 2"
        ) from exc
