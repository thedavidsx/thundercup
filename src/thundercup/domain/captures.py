"""Capturas: fotogramas del archivo asociados a su tiempo real."""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from enum import StrEnum


class CaptureOrigin(StrEnum):
    INTERVAL = "interval"
    VISUAL = "visual"
    MANUAL = "manual"


@dataclass(frozen=True, slots=True)
class Capture:
    """`time_ms` es la marca real del fotograma, no la solicitada.

    `file` es el nombre dentro del área de trabajo; nunca una ruta absoluta.
    """

    id: str
    time_ms: int
    file: str
    origin: CaptureOrigin
    included: bool = True
    segment_id: str | None = None

    @property
    def thumbnail(self) -> str:
        return f"{self.id}.jpg"


def interval_instants(duration_ms: int, interval_ms: int) -> list[int]:
    """0, paso, 2·paso… sin pedir el instante final, que ya no tiene imagen."""
    if interval_ms <= 0:
        raise ValueError("el intervalo debe ser positivo")
    return list(range(0, duration_ms, interval_ms))


def merge_instants(
    interval: list[int], visual: list[int], nearby_ms: int
) -> list[tuple[int, CaptureOrigin]]:
    """Híbrido: el cambio visual manda; se omite la cadencia que cae casi encima de uno."""
    changes = sorted(set(visual))
    merged = [(instant, CaptureOrigin.VISUAL) for instant in changes]
    for instant in interval:
        position = bisect_left(changes, instant)
        near = changes[max(0, position - 1) : position + 1]
        if all(abs(instant - change) > nearby_ms for change in near):
            merged.append((instant, CaptureOrigin.INTERVAL))
    return sorted(merged)
