"""Tramos donde el motor probablemente se perdió: bucles y texto sobre un silencio.

Arrastrar el texto anterior como contexto da frases más coherentes, pero un error se contagia:
una repetición lleva a otra y un silencio se llena con lo último que se dijo. Esta guardia mira lo
que sale, retiene lo último para poder retirarlo y señala el tramo que conviene volver a
transcribir sin contexto.
"""

from __future__ import annotations

import re
import unicodedata
import zlib
from collections.abc import Sequence
from dataclasses import dataclass, field

from videoscriptio.domain.phrases import PAUSE_MS, RawWord

LOOP_REPEATS = 3  # el mismo texto tres veces, sin una pausa entre medio, es un bucle
NO_SPEECH = 0.6
LOW_CONFIDENCE = -1.0
COMPRESSION = 2.4  # igual que el umbral del propio motor
_MIN_CHARS_FOR_RATIO = 40
_WORD = re.compile(r"\w+", re.UNICODE)


@dataclass(frozen=True, slots=True)
class Heard:
    """Lo que el motor dijo de un tramo, con lo que sabe de su propia confianza."""

    start_ms: int
    end_ms: int
    text: str
    no_speech_prob: float = 0.0
    avg_logprob: float = 0.0
    words: tuple[RawWord, ...] = field(default=(), repr=False)


@dataclass(frozen=True, slots=True)
class Verdict:
    settled: tuple[Heard, ...]
    redo: tuple[int, int] | None = None  # (inicio_ms, fin_ms) por volver a transcribir sin contexto


def _key(text: str) -> str:
    folded = unicodedata.normalize("NFD", text.casefold())
    return " ".join(_WORD.findall("".join(c for c in folded if not unicodedata.combining(c))))


def compression_ratio(text: str) -> float:
    data = text.encode("utf-8")
    return len(data) / max(1, len(zlib.compress(data)))


def is_doubtful(heard: Heard) -> bool:
    """Texto sobre un silencio, o tan repetitivo que no puede ser habla."""
    silent = heard.no_speech_prob > NO_SPEECH and heard.avg_logprob < LOW_CONFIDENCE
    looped = len(heard.text) >= _MIN_CHARS_FOR_RATIO and compression_ratio(heard.text) > COMPRESSION
    return silent or looped


def suspicious_span(items: Sequence[Heard]) -> tuple[int, int] | None:
    """Índices (primero, último) del primer tramo dudoso, o None."""
    keys = [_key(item.text) for item in items]
    start = 0
    for index, item in enumerate(items):
        if is_doubtful(item):
            return index, index
        apart = index > 0 and item.start_ms - items[index - 1].end_ms >= PAUSE_MS
        if apart or keys[index] != keys[start]:
            start = index
        if keys[index] and index - start + 1 >= LOOP_REPEATS:
            return start, index
    return None


class ContinuityGuard:
    """Retiene los últimos segmentos hasta saber si forman parte de un bucle."""

    def __init__(self) -> None:
        self._held: list[Heard] = []

    def push(self, heard: Heard) -> Verdict:
        self._held.append(heard)
        span = suspicious_span(self._held)
        if span is not None:
            first, last = span
            settled = tuple(self._held[:first])
            redo = (self._held[first].start_ms, self._held[last].end_ms)
            self._held = []
            return Verdict(settled, redo)
        keep = LOOP_REPEATS - 1
        settled = tuple(self._held[:-keep])
        self._held = self._held[-keep:]
        return Verdict(settled)

    def flush(self) -> tuple[Heard, ...]:
        settled, self._held = tuple(self._held), []
        return settled
