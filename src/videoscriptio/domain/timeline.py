"""Tiempo del video: enteros en milisegundos desde el inicio de reproducción."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, order=True)
class Interval:
    """Intervalo semiabierto [start_ms, end_ms)."""

    start_ms: int
    end_ms: int

    def __post_init__(self) -> None:
        if self.start_ms < 0 or self.end_ms <= self.start_ms:
            raise ValueError("intervalo inválido")

    def contains(self, instant_ms: int) -> bool:
        return self.start_ms <= instant_ms < self.end_ms


def format_clock(ms: int, *, long: bool | None = None) -> str:
    """mm:ss y, desde una hora (o si `long`), hh:mm:ss."""
    total = max(0, ms) // 1000
    hours, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, 60)
    if long or (long is None and hours):
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{hours * 60 + minutes:02d}:{seconds:02d}"
