"""Qué extraer del video."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from videoscriptio.domain.media import Media
from videoscriptio.domain.voice_prompt import MAX_NAMES_CHARS


class CaptureMethod(StrEnum):
    HYBRID = "hybrid"
    VISUAL = "visual"
    INTERVAL = "interval"
    MANUAL = "manual"

    @property
    def uses_interval(self) -> bool:
        return self in (CaptureMethod.HYBRID, CaptureMethod.INTERVAL)


INTERVAL_CHOICES_S = (5, 10, 15, 30, 60)
MAX_INTERVAL_MS = 3_600_000


@dataclass(frozen=True, slots=True)
class ExtractionOptions:
    """`language` es un código ISO o None para detectarlo.

    `hotwords` son nombres o siglas del video, de la persona. No se registra: queda fuera de `repr`.
    """

    transcribe: bool = True
    language: str | None = None
    captures: bool = True
    method: CaptureMethod = CaptureMethod.HYBRID
    interval_ms: int = 15_000
    skip_similar: bool = True
    hotwords: str = field(default="", repr=False)

    def __post_init__(self) -> None:
        if not 0 < self.interval_ms <= MAX_INTERVAL_MS:
            raise ValueError("intervalo fuera de rango")
        if len(self.hotwords) > MAX_NAMES_CHARS:
            raise ValueError("demasiadas palabras propias")

    @property
    def any_task(self) -> bool:
        return self.transcribe or self.captures

    def allowed_for(self, media: Media) -> bool:
        return self.any_task and (media.has_audio or not self.transcribe)
