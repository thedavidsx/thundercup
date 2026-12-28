"""Resultado de un trabajo, completo o parcial."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from videoscriptio.domain.captures import Capture
from videoscriptio.domain.errors import ErrorCode
from videoscriptio.domain.segments import Segment


class Task(StrEnum):
    TRANSCRIPTION = "transcription"
    CAPTURES = "captures"


@dataclass(frozen=True, slots=True)
class Incident:
    """Tarea que no terminó y por qué."""

    task: Task
    code: ErrorCode


@dataclass(frozen=True, slots=True)
class JobResult:
    captures: tuple[Capture, ...] = ()
    segments: tuple[Segment, ...] = ()
    language: str | None = None
    completed: frozenset[Task] = frozenset()
    incidents: tuple[Incident, ...] = ()
    cancelled: bool = False

    @property
    def has_content(self) -> bool:
        return bool(self.captures or self.segments)

    @property
    def silent(self) -> bool:
        """La transcripción terminó bien y no encontró voz."""
        return Task.TRANSCRIPTION in self.completed and not self.segments
