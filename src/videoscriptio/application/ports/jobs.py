"""Avance y cancelación de un trabajo."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class Stage(StrEnum):
    PREPARING_AUDIO = "preparing_audio"
    TRANSCRIBING = "transcribing"
    DETECTING_CHANGES = "detecting_changes"
    EXTRACTING_CAPTURES = "extracting_captures"


@dataclass(frozen=True, slots=True)
class Progress:
    """`fraction` es None cuando el avance no se puede medir."""

    stage: Stage
    fraction: float | None = None


class ProgressSink(Protocol):
    def report(self, progress: Progress) -> None: ...


class JobJournal(Protocol):
    """Deja constancia de un trabajo. Solo admite identificadores opacos, nunca texto ni rutas."""

    def record(
        self,
        event: str,
        *,
        job: str = "",
        code: str = "",
        elapsed_ms: int | None = None,
        http: int | None = None,
    ) -> None:
        """`http` es el número con que respondió un servidor."""
        ...

    def failure(self, error: BaseException, *, job: str = "") -> None:
        """Una falla no prevista: tipo, módulo y línea. Nunca su mensaje."""
        ...


class Cancellation(Protocol):
    @property
    def requested(self) -> bool: ...

    def check(self) -> None:
        """Lanza VideoScriptioError(CANCELLED) si se pidió cancelar."""
        ...
