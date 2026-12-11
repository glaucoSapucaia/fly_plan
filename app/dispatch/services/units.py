from __future__ import annotations


def hhmm(total_minutes: float) -> str:
    """Formata minutos como hh:mm."""
    total_minutes = round(total_minutes)
    sign = "-" if total_minutes < 0 else ""
    total_minutes = abs(total_minutes)
    hours, minutes = divmod(total_minutes, 60)
    return f"{sign}{hours:02d}:{minutes:02d}"


def liters_to_kg(liters: float, density_kg_per_l: float) -> float:
    return liters * density_kg_per_l
