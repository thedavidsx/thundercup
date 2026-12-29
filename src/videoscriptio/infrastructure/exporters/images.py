"""PNG: las capturas originales, sin recomprimir, en `imagenes/`."""

from __future__ import annotations

from videoscriptio.application.exports.document import ExportDocument, ExportFormat
from videoscriptio.application.ports.exports import ImageSource, StagedExport
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class PngExporter:
    format = ExportFormat.PNG

    def export(self, document: ExportDocument, images: ImageSource, staged: StagedExport) -> None:
        captures = document.captures
        if not captures:
            raise VideoScriptioError(ErrorCode.EXPORT_EMPTY)
        for capture in captures:
            content = images.read(capture.source)
            if not content.startswith(_PNG_SIGNATURE):
                raise VideoScriptioError(ErrorCode.EXPORT_INVALID)
            staged.write(capture.relative_path, content)
