"""
Utilidades de fecha/hora.
"""
from datetime import datetime, timezone


def utcnow() -> datetime:
    """Timestamp UTC actual (naive para compatibilidad con SQLAlchemy)."""
    return datetime.utcnow()


def format_dt(dt: datetime | None, fmt: str = "%d/%m/%Y %H:%M") -> str:
    """Formatea un datetime para mostrar en UI. Retorna '-' si es None."""
    if dt is None:
        return "-"
    return dt.strftime(fmt)


def duration_str(start: datetime | None, end: datetime | None) -> str:
    """Retorna la duración entre dos datetimes como string legible."""
    if start is None or end is None:
        return "-"
    delta = end - start
    total = int(delta.total_seconds())
    if total < 60:
        return f"{total}s"
    minutes, secs = divmod(total, 60)
    return f"{minutes}m {secs}s"
