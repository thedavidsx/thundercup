"""Documento inmutable que reciben todos los exportadores."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from videoscriptio.application.exports.names import safe_name
from videoscriptio.domain.association import segment_at
from videoscriptio.domain.captures import Capture
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.segments import Segment, clean_text
from videoscriptio.domain.timeline import format_clock

IMAGES_FOLDER = "imagenes"
_LONG_FROM_MS = 3_600_000
_EXTENSIONS = {"txt": "txt", "srt": "srt", "markdown": "md", "pdf": "pdf", "zip": "zip"}


class ExportFormat(StrEnum):
    TXT = "txt"
    SRT = "srt"
    MARKDOWN = "markdown"
    PNG = "png"
    PDF = "pdf"
    ZIP = "zip"


class WarningKind(StrEnum):
    MISSING_GLYPHS = "missing_glyphs"


@dataclass(frozen=True, slots=True)
class ExportWarning:
    """Algo salió publicado pero no del todo fiel. `detail` es dato sin confianza."""

    format: ExportFormat
    kind: WarningKind
    detail: str = ""


@dataclass(frozen=True, slots=True)
class ExportOptions:
    """`show_times` solo afecta a TXT y Markdown: el SRT conserva siempre sus marcas."""

    formats: frozenset[ExportFormat]
    show_times: bool = True

    def __post_init__(self) -> None:
        if not self.formats:
            raise ValueError("falta al menos un formato")


@dataclass(frozen=True, slots=True)
class ExportCapture:
    """`source` es el nombre en el área de trabajo; `name` el que lleva dentro de `imagenes/`."""

    number: int
    time_ms: int
    source: str
    name: str

    @property
    def relative_path(self) -> str:
        return f"{IMAGES_FOLDER}/{self.name}"


@dataclass(frozen=True, slots=True)
class TimelineEntry:
    """Un segmento con sus capturas, o una captura que cae en una pausa (`text` es None)."""

    start_ms: int
    end_ms: int | None
    text: str | None
    captures: tuple[ExportCapture, ...] = ()


@dataclass(frozen=True, slots=True)
class ExportDocument:
    """`name` es el nombre seguro de la carpeta y los archivos; `title`, el texto visible."""

    title: str
    name: str
    entries: tuple[TimelineEntry, ...]
    show_times: bool
    long_clock: bool

    @property
    def segments(self) -> tuple[TimelineEntry, ...]:
        return tuple(entry for entry in self.entries if entry.text is not None)

    @property
    def captures(self) -> tuple[ExportCapture, ...]:
        return tuple(capture for entry in self.entries for capture in entry.captures)

    def clock(self, ms: int) -> str:
        return format_clock(ms, long=self.long_clock)

    def file_name(self, export_format: ExportFormat) -> str:
        """El archivo que deja cada formato de un solo archivo. Los exportadores y la vista
        previa leen el nombre de aquí, para que lo mostrado sea lo que se guarda."""
        return f"{self.name}.{_EXTENSIONS[export_format.value]}"

    def without_images(self) -> ExportDocument:
        """Para los formatos que enlazarían imágenes que no se publicaron."""
        kept = tuple(
            replace(entry, captures=()) for entry in self.entries if entry.text is not None
        )
        return replace(self, entries=kept)


def build_document(
    title: str,
    segments: Sequence[Segment],
    captures: Sequence[Capture],
    show_times: bool,
    duration_ms: int = 0,
) -> ExportDocument:
    """Congela la selección. Los segmentos vacíos se omiten y las capturas descartadas no entran.

    El reloj lleva hora (`01:02:33`) en todo el documento si el video dura una hora o más, como en
    Revisar. Sin duración conocida (0) se usa lo último que aparece.

    Cada captura va bajo el segmento que contiene su instante (D12). Las que caen en una pausa
    o en un segmento omitido van solas. Todo queda en orden cronológico.
    """
    kept = sorted(
        ((segment, clean_text(segment.text)) for segment in segments),
        key=lambda pair: pair[0].start_ms,
    )
    kept = [(segment, text) for segment, text in kept if text]
    ordered = sorted(
        (capture for capture in captures if capture.included),
        key=lambda capture: capture.time_ms,
    )
    last = max([capture.time_ms for capture in ordered] + [s.end_ms for s, _ in kept], default=0)
    long_clock = max(last, duration_ms) >= _LONG_FROM_MS
    owners = [segment for segment, _ in kept]
    under: dict[str, list[ExportCapture]] = {}
    alone: list[TimelineEntry] = []
    for number, capture in enumerate(ordered, 1):
        stamp = format_clock(capture.time_ms, long=long_clock).replace(":", "-")
        item = ExportCapture(number, capture.time_ms, capture.file, f"{number:03d}_{stamp}.png")
        owner = segment_at(owners, capture.time_ms)
        if owner is None:
            alone.append(TimelineEntry(capture.time_ms, None, None, (item,)))
        else:
            under.setdefault(owner.id, []).append(item)
    entries = [
        TimelineEntry(segment.start_ms, segment.end_ms, text, tuple(under.get(segment.id, ())))
        for segment, text in kept
    ]
    entries = sorted([*entries, *alone], key=lambda entry: entry.start_ms)
    if not entries:
        raise VideoScriptioError(ErrorCode.EXPORT_EMPTY)
    title = clean_text(title)
    return ExportDocument(title, safe_name(title), tuple(entries), show_times, long_clock)
