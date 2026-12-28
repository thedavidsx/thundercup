"""Puertos para leer medios. Los implementa infraestructura y los inyecta bootstrap."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from videoscriptio.application.ports.jobs import Cancellation
from videoscriptio.domain.media import Media


@dataclass(frozen=True, slots=True)
class ValidatedSource:
    """Archivo local, regular, legible y con firma de un contenedor admitido."""

    path: str = field(repr=False)
    name: str
    size: int
    modified_ns: int


@dataclass(frozen=True, slots=True)
class Frame:
    """Fotograma en PNG con su tiempo real de presentación."""

    time_ms: int
    width: int
    height: int
    png: bytes = field(repr=False)


class SourceValidator(Protocol):
    def validate(self, source: str) -> ValidatedSource: ...


class MediaProbe(Protocol):
    def probe(self, source: ValidatedSource) -> Media: ...


class WaveformReader(Protocol):
    def peaks(self, media: Media, bars: int, cancellation: Cancellation) -> tuple[float, ...]:
        """Nivel del audio en `bars` tramos iguales de la duración."""
        ...


class FrameReader(Protocol):
    def read(self, media: Media, at_ms: int, cancellation: Cancellation | None = None) -> Frame:
        """Devuelve el fotograma visible en `at_ms`: el último cuya marca es <= `at_ms`."""
        ...
