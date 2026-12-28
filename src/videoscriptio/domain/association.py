"""Asociación por tiempo. Coincidir en el tiempo no prueba que haya relación de contenido."""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence

from videoscriptio.domain.segments import Segment


def segment_at(segments: Sequence[Segment], instant_ms: int) -> Segment | None:
    """El segmento que contiene el instante; None si cae en una pausa.

    Si hay varios solapados manda el que comenzó más tarde. `segments` viene ordenado.
    """
    position = bisect_right(segments, instant_ms, key=lambda segment: segment.start_ms)
    for segment in reversed(segments[:position]):
        if segment.contains(instant_ms):
            return segment
    return None
