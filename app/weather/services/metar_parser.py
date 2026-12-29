"""Parser de METAR/SPECI via regex puro."""
from __future__ import annotations

import re
import datetime as dt
from datetime import timezone

from weather.models.metar import ParsedMetar, RunwayConditionGroup


# ---------------------------------------------------------------------------
# Padrões regex
# ---------------------------------------------------------------------------

_RE_STATION = re.compile(r"^(METAR|SPECI)\s+([A-Z]{4})\s|^([A-Z]{4})\s")
_RE_TIME = re.compile(r"\b(\d{2})(\d{2})(\d{2})Z\b")
_RE_WIND = re.compile(
    r"\b(VRB|(\d{3}))(\d{2,3})(G(\d{2,3}))?KT\b"
)
_RE_CAVOK = re.compile(r"\bCAVOK\b")
_RE_VIS_M = re.compile(r"\b(\d{4})\b(?!\s*FT)")   # 4 dígitos = metros
_RE_VIS_SM = re.compile(r"\b(\d+(?:/\d+)?|\d+\s\d+/\d+)SM\b")
_RE_CEILING = re.compile(r"\b(BKN|OVC)(\d{3})\b")
_RE_TEMP = re.compile(r"\b(M?\d{2})/(M?\d{2})\b")
_RE_QNH = re.compile(r"\bQ(\d{4})\b")
_RE_RWY = re.compile(r"\bR(\d{2}[LCR]?)/([0-9A-Z/]+)\b")
# Tempo presente: tokens reconhecíveis antes do campo temperatura
_WEATHER_TOKENS = re.compile(
    r"\b([+-]?(?:TS|TSRA|TSGR|TSGS|RASN|RASN|FZRA|FZDZ|SHRA|SHSN|SHRA|SHGR|SHGS|"
    r"RA|SN|GR|GS|DZ|SG|IC|PL|UP|BR|FG|MIFG|BCFG|PRFG|FU|DU|SA|HZ|PO|SQ|FC|SS|DS|VA))\b"
)


def _parse_temp_val(s: str) -> float:
    """Converte 'M05' → -5.0 e '18' → 18.0."""
    if s.startswith("M"):
        return -float(s[1:])
    return float(s)


def _infer_datetime(day: int, hour: int, minute: int) -> dt.datetime:
    """Combina dia/hora/minuto do grupo com o mês/ano atual (UTC)."""
    now = dt.datetime.now(tz=timezone.utc)
    # Se o dia do METAR for maior que o dia atual, estamos no mês anterior
    year = now.year
    month = now.month
    if day > now.day + 1:
        # retroage um mês
        if month == 1:
            month = 12
            year -= 1
        else:
            month -= 1
    try:
        return dt.datetime(year, month, day, hour, minute, tzinfo=timezone.utc)
    except ValueError:
        return now.replace(hour=hour, minute=minute, second=0, microsecond=0)


def _parse_sm_vis(token: str) -> int:
    """Converte string de visibilidade em SM para metros (arredondado)."""
    token = token.strip().upper().replace("SM", "").strip()
    if "/" in token:
        parts = token.split()
        if len(parts) == 2:
            # "1 1/2 SM" → 1.5
            whole = int(parts[0])
            num, den = parts[1].split("/")
            value = whole + int(num) / int(den)
        else:
            num, den = token.split("/")
            value = int(num) / int(den)
    else:
        value = float(token)
    return int(value * 1609.34)


def _extract_weather_tokens(raw: str) -> list[str]:
    """Extrai tokens de tempo presente do METAR."""
    # Pega tokens entre o vento/cavok/vis e o campo de temperatura
    # Estratégia: analisar tokens separados por espaço que correspondam
    # aos padrões de tempo presente reconhecíveis
    tokens = []
    seen = set()
    for m in _WEATHER_TOKENS.finditer(raw):
        tok = m.group(1)
        if tok not in seen:
            seen.add(tok)
            tokens.append(tok)
    return tokens


def _parse_rwycc(value_str: str) -> int | None:
    """Extrai RWYCC numérico do campo de condição de pista (último dígito do bloco)."""
    # Ex: "CLRD70" → None (pista limpa), "59/59" → 5
    # Formato simples: d1d2d3d4 onde d3=RWYCC
    # Tentamos extrair o primeiro dígito numérico significativo
    digits = re.findall(r"\d", value_str)
    if digits:
        try:
            return int(digits[0])
        except ValueError:
            pass
    return None


def _rwycc_to_condition(rwycc: int | None) -> str:
    if rwycc is None:
        return "dry"
    if rwycc == 6:
        return "dry"
    if rwycc == 5:
        return "wet"
    if rwycc in (1, 2, 3, 4):
        return "contaminated"
    return "wet"


# ---------------------------------------------------------------------------
# Função principal
# ---------------------------------------------------------------------------

def parse_metar(raw: str) -> ParsedMetar:
    """Parseia uma string METAR/SPECI e retorna um ParsedMetar."""
    text = raw.strip().upper()

    # Estação
    m = _RE_STATION.match(text)
    if m:
        station = m.group(2) or m.group(3)
    else:
        # Fallback: primeiro token de 4 letras maiúsculas
        tokens = text.split()
        station = next((t for t in tokens if re.match(r"^[A-Z]{4}$", t)), "XXXX")

    # Hora
    time_utc: dt.datetime | None = None
    m = _RE_TIME.search(text)
    if m:
        day, hour, minute = int(m.group(1)), int(m.group(2)), int(m.group(3))
        time_utc = _infer_datetime(day, hour, minute)

    # Vento
    wind_dir_deg: int | None = None
    wind_speed_kt = 0
    wind_gust_kt: int | None = None
    wind_variable = False
    m = _RE_WIND.search(text)
    if m:
        dir_str = m.group(1)
        if dir_str == "VRB":
            wind_variable = True
            wind_dir_deg = None
        else:
            wind_dir_deg = int(dir_str)
        wind_speed_kt = int(m.group(3))
        if m.group(5):
            wind_gust_kt = int(m.group(5))

    # CAVOK
    cavok = bool(_RE_CAVOK.search(text))

    # Visibilidade
    vis_m: int | None = None
    if not cavok:
        m = _RE_VIS_SM.search(text)
        if m:
            vis_m = _parse_sm_vis(m.group(0))
        else:
            # Visibilidade em metros: 4 dígitos que não sejam parte da hora ou altitude
            # Excluir matches dentro de grupos de nuvens (ex: SCT025 → 2500 não é vis)
            # Estratégia: buscar 4 dígitos que apareçam após o campo de vento
            wind_end = 0
            wm = _RE_WIND.search(text)
            if wm:
                wind_end = wm.end()
            # Procura 4 dígitos numéricos como token separado após o vento
            vis_match = re.search(r"(?<!\d)(\d{4})(?!\d)", text[wind_end:])
            if vis_match:
                val = int(vis_match.group(1))
                # Validação: vis em metros razoável (0-9999)
                if 0 <= val <= 9999:
                    vis_m = val

    # Teto (BKN ou OVC mais baixo)
    ceiling_ft: int | None = None
    for m in _RE_CEILING.finditer(text):
        alt_ft = int(m.group(2)) * 100
        if ceiling_ft is None or alt_ft < ceiling_ft:
            ceiling_ft = alt_ft

    # Tempo presente
    weather = _extract_weather_tokens(text)

    # Temperatura / ponto de orvalho
    temp_c: float | None = None
    dewpoint_c: float | None = None
    m = _RE_TEMP.search(text)
    if m:
        temp_c = _parse_temp_val(m.group(1))
        dewpoint_c = _parse_temp_val(m.group(2))

    # QNH
    altimeter_hpa: float | None = None
    m = _RE_QNH.search(text)
    if m:
        altimeter_hpa = float(m.group(1))

    # Condições de pista
    runway_conditions: list[RunwayConditionGroup] = []
    for m in _RE_RWY.finditer(text):
        rwy = m.group(1)
        val_str = m.group(2)
        rwycc = _parse_rwycc(val_str)
        cond = _rwycc_to_condition(rwycc)
        runway_conditions.append(
            RunwayConditionGroup(
                runway=rwy,
                condition=cond,  # type: ignore[arg-type]
                rwycc=rwycc,
                raw=m.group(0),
            )
        )

    return ParsedMetar(
        station=station,
        time_utc=time_utc,
        wind_dir_deg=wind_dir_deg,
        wind_speed_kt=wind_speed_kt,
        wind_gust_kt=wind_gust_kt,
        wind_variable=wind_variable,
        vis_m=vis_m,
        cavok=cavok,
        ceiling_ft=ceiling_ft,
        weather=weather,
        temp_c=temp_c,
        dewpoint_c=dewpoint_c,
        altimeter_hpa=altimeter_hpa,
        runway_conditions=runway_conditions,
        raw=raw,
        is_prototype=True,
    )


# ---------------------------------------------------------------------------
# Decodificação legível em português
# ---------------------------------------------------------------------------

_WEATHER_PT: dict[str, str] = {
    "TS": "trovoada",
    "TSRA": "trovoada com chuva",
    "TSGR": "trovoada com granizo",
    "TSGS": "trovoada com granizo pequeno",
    "RA": "chuva",
    "-RA": "chuva fraca",
    "+RA": "chuva forte",
    "SN": "neve",
    "-SN": "neve fraca",
    "+SN": "neve forte",
    "DZ": "chuvisco",
    "-DZ": "chuvisco fraco",
    "FZRA": "chuva congelante",
    "FZDZ": "chuvisco congelante",
    "GR": "granizo",
    "GS": "granizo pequeno",
    "SHRA": "pancadas de chuva",
    "SHRA": "pancadas de chuva",
    "SHSN": "pancadas de neve",
    "SHGR": "pancadas de granizo",
    "FG": "nevoeiro",
    "MIFG": "nevoeiro raso",
    "BCFG": "bancos de nevoeiro",
    "PRFG": "nevoeiro parcial",
    "BR": "névoa úmida",
    "HZ": "névoa seca",
    "FU": "fumaça",
    "DU": "poeira",
    "SA": "areia",
    "PO": "redemoinho de poeira",
    "SS": "tempestade de areia",
    "DS": "tempestade de poeira",
    "VA": "cinzas vulcânicas",
    "SQ": "rajada de vento",
    "FC": "tromba d'água",
}


def decode_metar_text(metar: ParsedMetar) -> str:
    """Retorna string legível em português para exibição CLI."""
    lines: list[str] = []

    # Estação e hora
    if metar.time_utc:
        hora = metar.time_utc.strftime("%d/%m %H:%MZ")
    else:
        hora = "hora desconhecida"
    lines.append(f"Estação: {metar.station}  —  {hora}")

    # Vento
    if metar.wind_variable:
        vento = f"variável {metar.wind_speed_kt} kt"
    elif metar.wind_dir_deg is not None:
        vento = f"{metar.wind_dir_deg:03d}° / {metar.wind_speed_kt} kt"
    else:
        vento = f"calmaria ({metar.wind_speed_kt} kt)"
    if metar.wind_gust_kt:
        vento += f" (rajadas {metar.wind_gust_kt} kt)"
    lines.append(f"Vento: {vento}")

    # Visibilidade
    if metar.cavok:
        lines.append("Visibilidade: CAVOK (> 10 km, sem CB/TS, sem teto abaixo de 5000 ft)")
    elif metar.vis_m is not None:
        vis_txt = f"{metar.vis_m} m"
        if metar.vis_m >= 9999:
            vis_txt = "> 10 km"
        lines.append(f"Visibilidade: {vis_txt}")
    else:
        lines.append("Visibilidade: não reportada")

    # Teto
    if metar.ceiling_ft is not None:
        lines.append(f"Teto: {metar.ceiling_ft} ft")
    else:
        lines.append("Teto: sem teto declarado (CAVOK ou FEW/SCT)")

    # Tempo presente
    if metar.weather:
        wx_pt = [_WEATHER_PT.get(w, w) for w in metar.weather]
        lines.append(f"Tempo presente: {', '.join(wx_pt)}")

    # Temperatura e ponto de orvalho
    if metar.temp_c is not None and metar.dewpoint_c is not None:
        lines.append(f"Temperatura: {metar.temp_c:.0f}°C  /  Orvalho: {metar.dewpoint_c:.0f}°C")

    # QNH
    if metar.altimeter_hpa is not None:
        lines.append(f"QNH: {metar.altimeter_hpa:.0f} hPa")

    # Condições de pista
    for rwy in metar.runway_conditions:
        cond_txt = {"dry": "seca", "wet": "molhada", "grass": "grama", "contaminated": "contaminada"}.get(
            rwy.condition, rwy.condition
        )
        lines.append(f"Pista {rwy.runway}: {cond_txt} (RWYCC {rwy.rwycc})")

    if metar.is_prototype:
        lines.append("[dado de amostra — não é observação real]")

    return "\n".join(lines)
