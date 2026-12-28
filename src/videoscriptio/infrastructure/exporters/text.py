"""TXT y SRT: texto plano."""

from __future__ import annotations

import re
import textwrap

from videoscriptio.application.exports.document import ExportDocument, ExportFormat
from videoscriptio.application.ports.exports import ImageSource, StagedExport
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError

_TXT_WIDTH = 88  # columnas, con el tiempo incluido
_CUE_TIME = re.compile(
    r"^(\d{2,}):([0-5]\d):([0-5]\d),(\d{3}) --> (\d{2,}):([0-5]\d):([0-5]\d),(\d{3})$"
)


class TxtExporter:
    format = ExportFormat.TXT

    def export(self, document: ExportDocument, images: ImageSource, staged: StagedExport) -> None:
        spoken = document.segments
        if not spoken:
            raise VideoScriptioError(ErrorCode.EXPORT_EMPTY)
        lines = [document.title, ""]
        for entry in spoken:
            text = entry.text or ""
            if not document.show_times:
                lines.append(text)
                continue
            # Tiempo, dos espacios y texto; si pasa de línea, sigue bajo el texto.
            mark = f"{document.clock(entry.start_ms)}  "
            lines.extend(
                textwrap.wrap(
                    text,
                    width=_TXT_WIDTH,
                    initial_indent=mark,
                    subsequent_indent=" " * len(mark),
                    break_long_words=True,
                    break_on_hyphens=False,
                )
            )
        staged.write(
            document.file_name(ExportFormat.TXT), ("\n".join(lines) + "\n").encode("utf-8")
        )


def _timestamp(ms: int) -> str:
    seconds, millis = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def _cue_text(text: str) -> str:
    """El SRT no tiene escape: lo que un reproductor tomaría por marca o por tiempo se cambia."""
    return text.replace("-->", "→").replace("<", "‹").replace(">", "›")


def render_srt(document: ExportDocument) -> str:
    blocks = [
        f"{number}\n{_timestamp(entry.start_ms)} --> {_timestamp(entry.end_ms or 0)}\n"
        f"{_cue_text(entry.text or '')}\n"
        for number, entry in enumerate(document.segments, 1)
    ]
    return "\n".join(blocks)


def parse_srt(data: bytes) -> list[tuple[int, int, str]]:
    """Lee un SRT como lo haría un reproductor estricto. Lanza ValueError si está mal formado."""
    cues: list[tuple[int, int, str]] = []
    for number, block in enumerate(
        data.decode("utf-8").replace("\r\n", "\n").strip().split("\n\n"), 1
    ):
        lines = block.split("\n")
        timing = _CUE_TIME.match(lines[1]) if len(lines) >= 3 else None
        if lines[0] != str(number) or timing is None:
            raise ValueError("bloque inválido")
        values = [int(group) for group in timing.groups()]
        start = ((values[0] * 60 + values[1]) * 60 + values[2]) * 1000 + values[3]
        end = ((values[4] * 60 + values[5]) * 60 + values[6]) * 1000 + values[7]
        text = "\n".join(lines[2:])
        if end <= start or not text.strip() or "-->" in text:
            raise ValueError("bloque inválido")
        cues.append((start, end, text))
    return cues


class SrtExporter:
    """Siempre con marcas de tiempo, y solo después de leer de vuelta lo que generó."""

    format = ExportFormat.SRT

    def export(self, document: ExportDocument, images: ImageSource, staged: StagedExport) -> None:
        spoken = document.segments
        if not spoken:
            raise VideoScriptioError(ErrorCode.EXPORT_EMPTY)
        content = render_srt(document).encode("utf-8")
        try:
            cues = parse_srt(content)
        except ValueError as error:
            raise VideoScriptioError(ErrorCode.EXPORT_INVALID) from error
        if [(start, end) for start, end, _ in cues] != [(e.start_ms, e.end_ms) for e in spoken]:
            raise VideoScriptioError(ErrorCode.EXPORT_INVALID)
        staged.write(document.file_name(ExportFormat.SRT), content)
