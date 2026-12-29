"""Qué hay para exportar y qué se guardaría, antes de escribir nada. Sin E/S."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from videoscriptio.application.exports.document import (
    IMAGES_FOLDER,
    ExportDocument,
    ExportFormat,
    build_document,
)
from videoscriptio.domain.captures import Capture
from videoscriptio.domain.segments import Segment

# El orden en que la pantalla ofrece y lista los formatos.
DISPLAY_ORDER = (
    ExportFormat.PDF,
    ExportFormat.MARKDOWN,
    ExportFormat.TXT,
    ExportFormat.SRT,
    ExportFormat.PNG,
    ExportFormat.ZIP,
)
_NEEDS_TEXT = frozenset({ExportFormat.TXT, ExportFormat.SRT, ExportFormat.MARKDOWN})


class NoticeKind(StrEnum):
    # Se elige Markdown, hay capturas incluidas y no se pidió PNG: el texto sale sin imágenes.
    MARKDOWN_WITHOUT_IMAGES = "markdown_without_images"


@dataclass(frozen=True, slots=True)
class PlannedItem:
    """Algo que quedará en la carpeta. `path` es relativo; la carpeta de imágenes trae `count`."""

    format: ExportFormat
    path: str
    count: int = 1


@dataclass(frozen=True, slots=True)
class ExportSummary:
    """Lo que hay que exportar hoy, ya congelado, y los formatos que no saldrían vacíos."""

    document: ExportDocument
    segments: int
    captures: int
    available: frozenset[ExportFormat]

    def items(self, formats: frozenset[ExportFormat]) -> tuple[PlannedItem, ...]:
        """Lo que quedaría en la carpeta con esos formatos, en el orden de la pantalla."""
        wanted = formats & self.available
        found: list[PlannedItem] = []
        for export_format in DISPLAY_ORDER:
            if export_format not in wanted:
                continue
            if export_format is ExportFormat.PNG:
                found.append(PlannedItem(export_format, f"{IMAGES_FOLDER}/", self.captures))
            else:
                found.append(PlannedItem(export_format, self.document.file_name(export_format)))
        return tuple(found)

    def notices(self, formats: frozenset[ExportFormat]) -> tuple[NoticeKind, ...]:
        if ExportFormat.MARKDOWN in formats and ExportFormat.PNG not in formats and self.captures:
            return (NoticeKind.MARKDOWN_WITHOUT_IMAGES,)
        return ()


def summarize(
    title: str,
    segments: Sequence[Segment],
    captures: Sequence[Capture],
    show_times: bool = True,
    duration_ms: int = 0,
) -> ExportSummary:
    """Lanza EXPORT_EMPTY si no hay texto ni capturas incluidas: no habría qué guardar."""
    document = build_document(title, segments, captures, show_times, duration_ms)
    spoken, pictured = len(document.segments), len(document.captures)
    available = {ExportFormat.PDF, ExportFormat.ZIP}
    if spoken:
        available |= _NEEDS_TEXT
    if pictured:
        available.add(ExportFormat.PNG)
    return ExportSummary(document, spoken, pictured, frozenset(available))
