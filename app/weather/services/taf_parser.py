"""Parser de TAF via regex puro."""
from __future__ import annotations

import re
import datetime as dt
from datetime import timezone

from weather.models.taf import ParsedTaf, TafGroup


# ---------------------------------------------------------------------------
# Padrões regex compartilhados com o parser de METAR
# ---------------------------------------------------------------------------

_RE_WIND = re.compile(r"\b(VRB|(\d{3}))(\d{2,3})(G(\d{2,3}))?KT\b")
_RE_CAVOK = re.compile(r"\bCAVOK\b")
_RE_VIS_M = re.compile(r"(?<!\d)(\d{4})(?!\d)")
_RE_VIS_SM = re.compile(r"\b(\d+(?:/\d+)?|\d+\s\d+/\d+)SM\b")
_RE_CEILING = re.compile(r"\b(BKN|OVC)(\d{3})\b")
_RE_WEATHER = re.compile(
    r"\b([+-]?(?:TS|TSRA|TSGR|TSGS|RASN|FZRA|FZDZ|SHRA|SHSN|SHGR|SHGS|"
    r"RA|SN|GR|GS|DZ|SG|IC|PL|UP|BR|FG|MIFG|BCFG|PRFG|FU|DU|SA|HZ|PO|SQ|FC|SS|DS|VA))\b"
)

# Cabeçalho do TAF: TAF [AMD] ICAO DDHHMMz DDhh/DDhh
_RE_HEADER = re.compile(
    r"TAF(?:\s+AMD)?\s+([A-Z]{4})\s+(\d{6})Z\s+(\d{2})(\d{2})/(\d{2})(\d{2})"
)

# Grupos de mudança
_RE_FM = re.compile(r"\bFM(\d{2})(\d{2})(\d{2})\b")  # FM DDHHmm
_RE_TEMPO_BECMG = re.compile(r"\b(TEMPO|BECMG)\s+(\d{2})(\d{2})/(\d{2})(\d{2})\b")
_RE_PROB = re.compile(r"\b(PROB30|PROB40)\s+(\d{2})(\d{2})/(\d{2})(\d{2})\b")

# Fim de TAF
_RE_ENDMARK = re.compile(r"=\s*$")


# ---------------------------------------------------------------------------
# Utilitários
# ---------------------------------------------------------------------------

def _infer_datetime(ref_month: int, ref_year: int, day: int, hour: int, minute: int = 0) -> dt.datetime:
    """Constrói datetime UTC a partir do dia/hora dentro do mês de referência.

    Se day=0 (ex: período "2412/2512" onde 25 é o dia seguinte), trata como
    dia normal dentro do mês. Se hour=24, avança para o próximo dia na hora 0.
    """
    _hour = hour
    _day = day
    _month = ref_month
    _year = ref_year

    if _hour == 24:
        _hour = 0
        try:
            base = dt.datetime(_year, _month, _day, 0, 0, tzinfo=timezone.utc)
            return base + dt.timedelta(days=1)
        except ValueError:
            pass

    # Se o dia excede os dias do mês, avança para o próximo mês
    try:
        return dt.datetime(_year, _month, _day, _hour, minute, tzinfo=timezone.utc)
    except ValueError:
        # Tenta mês seguinte
        if _month == 12:
            _month = 1
            _year += 1
        else:
            _month += 1
        return dt.datetime(_year, _month, 1, _hour, minute, tzinfo=timezone.utc)


def _parse_sm_vis(token: str) -> int:
    token = token.strip().upper().replace("SM", "").strip()
    if "/" in token:
        parts = token.split()
        if len(parts) == 2:
            whole = int(parts[0])
            num, den = parts[1].split("/")
            value = whole + int(num) / int(den)
        else:
            num, den = token.split("/")
            value = int(num) / int(den)
    else:
        value = float(token)
    return int(value * 1609.34)


def _parse_conditions(text: str) -> dict:
    """Parseia vento, vis, teto e tempo de um trecho de TAF."""
    wind_dir_deg: int | None = None
    wind_speed_kt = 0
    wind_gust_kt: int | None = None
    wind_variable = False
    vis_m: int | None = None
    cavok = False
    ceiling_ft: int | None = None
    weather: list[str] = []

    m = _RE_WIND.search(text)
    if m:
        dir_str = m.group(1)
        if dir_str == "VRB":
            wind_variable = True
        else:
            wind_dir_deg = int(dir_str)
        wind_speed_kt = int(m.group(3))
        if m.group(5):
            wind_gust_kt = int(m.group(5))

    if _RE_CAVOK.search(text):
        cavok = True
    else:
        sm = _RE_VIS_SM.search(text)
        if sm:
            vis_m = _parse_sm_vis(sm.group(0))
        else:
            wind_end = 0
            wm = _RE_WIND.search(text)
            if wm:
                wind_end = wm.end()
            vm = re.search(r"(?<!\d)(\d{4})(?!\d)", text[wind_end:])
            if vm:
                val = int(vm.group(1))
                if 0 <= val <= 9999:
                    vis_m = val

    for mc in _RE_CEILING.finditer(text):
        alt = int(mc.group(2)) * 100
        if ceiling_ft is None or alt < ceiling_ft:
            ceiling_ft = alt

    seen: set[str] = set()
    for mw in _RE_WEATHER.finditer(text):
        tok = mw.group(1)
        if tok not in seen:
            seen.add(tok)
            weather.append(tok)

    return {
        "wind_dir_deg": wind_dir_deg,
        "wind_speed_kt": wind_speed_kt,
        "wind_gust_kt": wind_gust_kt,
        "wind_variable": wind_variable,
        "vis_m": vis_m,
        "cavok": cavok,
        "ceiling_ft": ceiling_ft,
        "weather": weather,
    }


# ---------------------------------------------------------------------------
# Função principal
# ---------------------------------------------------------------------------

def parse_taf(raw: str) -> ParsedTaf:
    """Parseia uma string TAF e retorna um ParsedTaf."""
    text = raw.strip().upper()
    # Remove marcador de fim
    text = _RE_ENDMARK.sub("", text).strip()

    # Cabeçalho
    mh = _RE_HEADER.search(text)
    if not mh:
        # Tentativa sem hora de emissão: TAF ICAO DDhh/DDhh ...
        mh2 = re.search(r"TAF(?:\s+AMD)?\s+([A-Z]{4})\s+(\d{2})(\d{2})/(\d{2})(\d{2})", text)
        if mh2:
            station = mh2.group(1)
            issued_utc = None
            now = dt.datetime.now(tz=timezone.utc)
            vfrom_day, vfrom_hour = int(mh2.group(2)), int(mh2.group(3))
            vto_day, vto_hour = int(mh2.group(4)), int(mh2.group(5))
            valid_from = _infer_datetime(now.month, now.year, vfrom_day, vfrom_hour)
            valid_to = _infer_datetime(now.month, now.year, vto_day, vto_hour)
            if valid_to <= valid_from:
                valid_to += dt.timedelta(hours=24)
            header_end = mh2.end()
        else:
            # Fallback mínimo
            tokens = text.split()
            station = next((t for t in tokens if re.match(r"^[A-Z]{4}$", t)), "XXXX")
            now = dt.datetime.now(tz=timezone.utc)
            issued_utc = None
            valid_from = now
            valid_to = now + dt.timedelta(hours=24)
            header_end = 0
    else:
        station = mh.group(1)
        # Hora de emissão
        now = dt.datetime.now(tz=timezone.utc)
        iss_day = int(mh.group(2)[:2])
        iss_hour = int(mh.group(2)[2:4])
        iss_min = int(mh.group(2)[4:6])
        issued_utc = _infer_datetime(now.month, now.year, iss_day, iss_hour, iss_min)
        # Período de validade
        vfrom_day, vfrom_hour = int(mh.group(3)), int(mh.group(4))
        vto_day, vto_hour = int(mh.group(5)), int(mh.group(6))
        valid_from = _infer_datetime(now.month, now.year, vfrom_day, vfrom_hour)
        valid_to = _infer_datetime(now.month, now.year, vto_day, vto_hour)
        # Se vto < vfrom (mudança de mês), adiciona 24 h
        if valid_to <= valid_from:
            valid_to += dt.timedelta(hours=24)
        header_end = mh.end()

    # Fatiar o corpo por grupo de mudança
    # Dividimos o corpo em segmentos identificados por seus marcadores
    body = text[header_end:].strip()

    # Identificar posições de todos os marcadores de grupo
    markers: list[tuple[int, str, dt.datetime | None, dt.datetime | None]] = []

    for m in _RE_FM.finditer(body):
        day, hour, minute = int(m.group(1)), int(m.group(2)), int(m.group(3))
        gfrom = _infer_datetime(now.month, now.year, day, hour, minute)
        markers.append((m.start(), "FM", gfrom, None))

    for m in _RE_TEMPO_BECMG.finditer(body):
        gtype = m.group(1)
        gfrom = _infer_datetime(now.month, now.year, int(m.group(2)), int(m.group(3)))
        gto = _infer_datetime(now.month, now.year, int(m.group(4)), int(m.group(5)))
        if gto <= gfrom:
            gto += dt.timedelta(hours=24)
        markers.append((m.start(), gtype, gfrom, gto))

    for m in _RE_PROB.finditer(body):
        gtype = m.group(1)  # "PROB30" or "PROB40"
        gfrom = _infer_datetime(now.month, now.year, int(m.group(2)), int(m.group(3)))
        gto = _infer_datetime(now.month, now.year, int(m.group(4)), int(m.group(5)))
        if gto <= gfrom:
            gto += dt.timedelta(hours=24)
        markers.append((m.start(), gtype, gfrom, gto))

    # Ordenar por posição no texto
    markers.sort(key=lambda x: x[0])

    groups: list[TafGroup] = []

    # Grupo BASE: do início do body até o primeiro marcador
    base_end = markers[0][0] if markers else len(body)
    base_text = body[:base_end]
    base_cond = _parse_conditions(base_text)
    groups.append(
        TafGroup(
            group_type="BASE",
            valid_from=valid_from,
            valid_to=markers[0][2] if markers else valid_to,
            **base_cond,
        )
    )

    # Grupos de mudança
    for i, (pos, gtype, gfrom, gto) in enumerate(markers):
        next_pos = markers[i + 1][0] if i + 1 < len(markers) else len(body)
        segment = body[pos:next_pos]
        cond = _parse_conditions(segment)

        # Para FM: valid_to é início do próximo FM ou fim do TAF
        if gtype == "FM":
            if i + 1 < len(markers):
                g_to = markers[i + 1][2]
            else:
                g_to = valid_to
        else:
            g_to = gto

        groups.append(
            TafGroup(
                group_type=gtype,  # type: ignore[arg-type]
                valid_from=gfrom,
                valid_to=g_to,
                **cond,
            )
        )

    return ParsedTaf(
        station=station,
        issued_utc=issued_utc,
        valid_from=valid_from,
        valid_to=valid_to,
        groups=groups,
        raw=raw,
        is_prototype=True,
    )


# ---------------------------------------------------------------------------
# Decodificação legível
# ---------------------------------------------------------------------------

_WEATHER_PT: dict[str, str] = {
    "TS": "trovoada",
    "TSRA": "trovoada com chuva",
    "TSGR": "trovoada com granizo",
    "RA": "chuva",
    "-RA": "chuva fraca",
    "+RA": "chuva forte",
    "SN": "neve",
    "DZ": "chuvisco",
    "FZRA": "chuva congelante",
    "GR": "granizo",
    "GS": "granizo pequeno",
    "SHRA": "pancadas de chuva",
    "SHSN": "pancadas de neve",
    "SHGR": "pancadas de granizo",
    "FG": "nevoeiro",
    "MIFG": "nevoeiro raso",
    "BCFG": "bancos de nevoeiro",
    "BR": "névoa úmida",
    "HZ": "névoa seca",
    "FU": "fumaça",
    "CB": "cumulonimbus",
}

_GROUP_PT = {
    "BASE": "Condição base",
    "FM": "A partir de",
    "TEMPO": "Temporariamente",
    "BECMG": "Tornando-se",
    "PROB30": "30% de probabilidade",
    "PROB40": "40% de probabilidade",
}


def _fmt_dt(d: dt.datetime | None) -> str:
    if d is None:
        return "?"
    return d.strftime("%d/%m %H:%MZ")


def decode_taf_text(taf: ParsedTaf) -> str:
    """Retorna string legível em português para exibição CLI."""
    lines: list[str] = []

    issued = _fmt_dt(taf.issued_utc)
    vfrom = _fmt_dt(taf.valid_from)
    vto = _fmt_dt(taf.valid_to)
    lines.append(f"TAF {taf.station}  emitido {issued}  válido {vfrom} – {vto}")

    for g in taf.groups:
        label = _GROUP_PT.get(g.group_type, g.group_type)
        period = f"{_fmt_dt(g.valid_from)} – {_fmt_dt(g.valid_to)}"
        lines.append(f"\n  [{label}]  {period}")

        if g.wind_variable:
            vento = f"variável {g.wind_speed_kt} kt"
        elif g.wind_dir_deg is not None:
            vento = f"{g.wind_dir_deg:03d}° / {g.wind_speed_kt} kt"
        else:
            vento = f"{g.wind_speed_kt} kt"
        if g.wind_gust_kt:
            vento += f" (raj. {g.wind_gust_kt} kt)"
        lines.append(f"    Vento: {vento}")

        if g.cavok:
            lines.append("    Visibilidade: CAVOK")
        elif g.vis_m is not None:
            vis_txt = f"{g.vis_m} m" if g.vis_m < 9999 else "> 10 km"
            lines.append(f"    Visibilidade: {vis_txt}")

        if g.ceiling_ft is not None:
            lines.append(f"    Teto: {g.ceiling_ft} ft")

        if g.weather:
            wx_pt = [_WEATHER_PT.get(w, w) for w in g.weather]
            lines.append(f"    Tempo: {', '.join(wx_pt)}")

    if taf.is_prototype:
        lines.append("\n  [dado de amostra — não é TAF real]")

    return "\n".join(lines)
