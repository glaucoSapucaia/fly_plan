from __future__ import annotations


def hhmm(total_minutes: float) -> str:
    """Formata minutos como hh:mm."""
    total_minutes = round(total_minutes)
    sign = "-" if total_minutes < 0 else ""
    total_minutes = abs(total_minutes)
    hours, minutes = divmod(total_minutes, 60)
    return f"{sign}{hours:02d}:{minutes:02d}"


def parse_hhmm(text: str) -> float:
    """Converte 'hh:mm' em minutos; aceita também 'hmm'/'mm'."""
    raw = text.strip().replace(",", ":")
    if ":" not in raw:
        raw = raw.zfill(4)
        raw = f"{raw[:-2]}:{raw[-2:]}"
    hours_s, minutes_s = raw.split(":", 1)
    return float(hours_s) * 60 + float(minutes_s)


def liters_to_kg(liters: float, density_kg_per_l: float) -> float:
    return liters * density_kg_per_l
