"""Estado editable de la revisión, sin saber de ventanas."""

from __future__ import annotations

import unicodedata
from bisect import bisect_right, insort
from collections.abc import Sequence
from dataclasses import replace

from videoscriptio.domain.association import segment_at
from videoscriptio.domain.captures import Capture, CaptureOrigin
from videoscriptio.domain.job import JobResult
from videoscriptio.domain.segments import Segment, clean_text


def _plain(text: str) -> str:
    """Para buscar sin importar mayúsculas ni tildes."""
    decomposed = unicodedata.normalize("NFD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


class Review:
    def __init__(self, result: JobResult) -> None:
        self._recognized: tuple[Segment, ...] = ()
        self._segments: list[Segment] = []
        self._captures: list[Capture] = []
        self.reload(result)

    def reload(self, result: JobResult) -> None:
        """Pone al día la revisión con otro resultado del mismo trabajo, sin botar lo hecho.

        Las correcciones se quedan mientras el texto reconocido sea el mismo. Las capturas
        agregadas a mano se quedan siempre, y una que vuelve a salir conserva su marca.
        """
        if result.segments != self._recognized:
            self._recognized = result.segments
            self._segments = list(result.segments)
        captures = {capture.id: capture for capture in result.captures}
        for old in self._captures:
            if old.origin is CaptureOrigin.MANUAL:
                captures[old.id] = old  # mismo identificador, mismo fotograma: no se repite
            elif old.id in captures:
                captures[old.id] = replace(captures[old.id], included=old.included)
        self._captures = sorted(map(self._linked, captures.values()), key=lambda c: c.time_ms)

    @property
    def corrected(self) -> bool:
        return any(segment.edited_text is not None for segment in self._segments)

    @property
    def segments(self) -> tuple[Segment, ...]:
        return tuple(self._segments)

    @property
    def captures(self) -> tuple[Capture, ...]:
        return tuple(self._captures)

    @property
    def included_count(self) -> int:
        return sum(capture.included for capture in self._captures)

    def segment_at(self, instant_ms: int) -> Segment | None:
        return segment_at(self._segments, instant_ms)

    def capture_at(self, instant_ms: int) -> Capture | None:
        """La última captura tomada hasta ese instante."""
        position = bisect_right(self._captures, instant_ms, key=lambda capture: capture.time_ms)
        return self._captures[position - 1] if position else None

    def search(self, query: str) -> tuple[Segment, ...]:
        wanted = _plain(clean_text(query))
        if not wanted:
            return self.segments
        return tuple(segment for segment in self._segments if wanted in _plain(segment.text))

    def edit(self, segment_id: str, text: str) -> bool:
        """Corrige el texto sin tocar lo reconocido ni los tiempos. Dice si algo cambió."""
        index = self._index(self._segments, segment_id)
        segment = self._segments[index]
        text = clean_text(text)
        edited = None if text == segment.original_text else text
        if edited == segment.edited_text:
            return False
        self._segments[index] = replace(segment, edited_text=edited)
        return True

    def include(self, capture_id: str, included: bool) -> bool:
        index = self._index(self._captures, capture_id)
        if self._captures[index].included == included:
            return False
        self._captures[index] = replace(self._captures[index], included=included)
        return True

    def include_all(self, included: bool) -> None:
        self._captures = [replace(capture, included=included) for capture in self._captures]

    def add(self, capture: Capture) -> None:
        """Agrega en orden. Si ese fotograma ya estaba, lo recupera en vez de repetirlo."""
        if any(existing.id == capture.id for existing in self._captures):
            self.include(capture.id, True)
            return
        insort(self._captures, self._linked(capture), key=lambda item: item.time_ms)

    def _linked(self, capture: Capture) -> Capture:
        segment = segment_at(self._segments, capture.time_ms)
        return replace(capture, segment_id=segment.id if segment else None)

    @staticmethod
    def _index(items: Sequence[Segment | Capture], identifier: str) -> int:
        return next(index for index, item in enumerate(items) if item.id == identifier)
