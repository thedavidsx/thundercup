from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from videoscriptio.application.ports.jobs import Cancellation
from videoscriptio.domain.media import Media


@dataclass(frozen=True, slots=True)
class ReducedImage:
    """Miniatura para la galería y huella opaca para comparar."""

    thumbnail: bytes = field(repr=False)
    fingerprint: bytes = field(repr=False)


class ImageProcessor(Protocol):
    def reduce(self, png: bytes) -> ReducedImage: ...

    def similar(self, first: bytes, second: bytes) -> bool:
        """Compara dos huellas."""
        ...


class ChangeDetector(Protocol):
    def detect(
        self, media: Media, cancellation: Cancellation, on_progress: Callable[[float], None]
    ) -> list[int]:
        """Instantes en ms, en orden, donde quedó a la vista algo distinto."""
        ...
