"""Estado editable de la revisión, sin saber de ventanas."""

from __future__ import annotations

import unicodedata
from bisect import bisect_right, insort
from collections import defaultdict, deque
from collections.abc import Sequence
from dataclasses import replace

from videoscriptio.domain.association import segment_at
from videoscriptio.domain.captures import Capture, CaptureOrigin
from videoscriptio.domain.job import JobResult
from videoscriptio.domain.segments import Segment, clean_text
from videoscriptio.domain.timeline import format_clock


def _plain(text: str) -> str:
    """Para buscar sin importar mayúsculas ni tildes."""
    decomposed = unicodedata.normalize("NFD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def describe_lost(segments: Sequence[Segment], duration_ms: int) -> str:
    """Las correcciones que no calzaron, cada una con su minuto, para mostrarlas y copiarlas."""
    long = duration_ms >= 3_600_000
    return "\n\n".join(
        f"[{format_clock(s.start_ms, long=long)}] {s.text or '(dejaste esta frase sin texto)'}"
        for s in segments
    )


def _phrase(segment: Segment) -> tuple[int, int, str]:
    """Lo que hace que dos segmentos sean la misma frase. El identificador no: es la posición."""
    return segment.start_ms, segment.end_ms, segment.original_text


class Review:
    def __init__(self, result: JobResult) -> None:
        self._recognized: tuple[Segment, ...] = ()
        self._segments: list[Segment] = []
        self._captures: list[Capture] = []
        self._lost: list[Segment] = []
        self.reload(result)

    def reload(self, result: JobResult) -> None:
        """Pone al día la revisión con otro resultado del mismo trabajo, sin botar lo hecho.

        Una corrección pasa al texto nuevo solo si la frase tiene el mismo inicio, fin y texto
        original; las demás quedan en `lost`. Las capturas agregadas a mano se quedan siempre, y
        una que vuelve a salir conserva su marca.
        """
        if result.segments != self._recognized:
            self._recognized = result.segments
            self._carry_over(result.segments)
        captures = {capture.id: capture for capture in result.captures}
        for old in self._captures:
            if old.origin is CaptureOrigin.MANUAL:
                captures[old.id] = old  # mismo identificador, mismo fotograma: no se repite
            elif old.id in captures:
                captures[old.id] = replace(captures[old.id], included=old.included)
        self._captures = sorted(map(self._linked, captures.values()), key=lambda c: c.time_ms)

    def _carry_over(self, heard: tuple[Segment, ...]) -> None:
        # Las frases repetidas se emparejan en orden: cada corrección tiene un solo destino.
        before: defaultdict[tuple[int, int, str], deque[Segment]] = defaultdict(deque)
        for segment in self._segments:
            before[_phrase(segment)].append(segment)
        self._segments = []
        for segment in heard:
            if same := before.get(_phrase(segment)):
                segment = replace(segment, edited_text=same.popleft().edited_text)
            self._segments.append(segment)
        left = [s for queue in before.values() for s in queue if s.edited_text is not None]
        self._lost = sorted(self._lost + left, key=lambda s: (s.start_ms, s.end_ms))

    @property
    def lost(self) -> tuple[Segment, ...]:
        """Correcciones que no encontraron su frase, hasta que la persona las descarte."""
        return tuple(self._lost)

    def dismiss_lost(self) -> None:
        self._lost = []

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
