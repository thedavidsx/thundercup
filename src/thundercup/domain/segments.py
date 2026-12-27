"""Texto reconocido, con sus tiempos."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

_SPACES = re.compile(r"\s+")
_INVISIBLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]")


def clean_text(text: str) -> str:
    """Una línea, sin caracteres de control ni marcas que inviertan la lectura."""
    return _SPACES.sub(" ", _INVISIBLE.sub("", text)).strip()


@dataclass(frozen=True, slots=True)
class Segment:
    """Intervalo [start_ms, end_ms). Lo reconocido no cambia; la corrección va aparte."""

    id: str
    start_ms: int
    end_ms: int
    original_text: str
    edited_text: str | None = None

    @property
    def text(self) -> str:
        return self.original_text if self.edited_text is None else self.edited_text

    def contains(self, instant_ms: int) -> bool:
        return self.start_ms <= instant_ms < self.end_ms


@dataclass(frozen=True, slots=True)
class RawSegment:
    """Lo que entrega un motor, sin garantías."""

    start_ms: int
    end_ms: int
    text: str


def normalize(raw: Iterable[RawSegment], duration_ms: int) -> tuple[Segment, ...]:
    """Ordena, recorta a la duración y descarta lo vacío. No une ni reescribe texto."""
    kept: list[tuple[int, int, str]] = []
    for item in raw:
        start = max(0, item.start_ms)
        end = min(duration_ms, item.end_ms)
        text = clean_text(item.text)
        if text and start < end:
            kept.append((start, end, text))
    kept.sort(key=lambda item: item[:2])
    return tuple(
        Segment(f"s{number:06d}", start, end, text)
        for number, (start, end, text) in enumerate(kept, 1)
    )
