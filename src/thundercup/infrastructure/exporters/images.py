"""PNG: las capturas originales, sin recomprimir, en `imagenes/`."""

from __future__ import annotations

from thundercup.application.exports.document import ExportDocument, ExportFormat
from thundercup.application.ports.exports import ImageSource, StagedExport
from thundercup.domain.errors import ErrorCode, ThunderCupError

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class PngExporter:
    format = ExportFormat.PNG

    def export(self, document: ExportDocument, images: ImageSource, staged: StagedExport) -> None:
        captures = document.captures
        if not captures:
            raise ThunderCupError(ErrorCode.EXPORT_EMPTY)
        for capture in captures:
            content = images.read(capture.source)
            if not content.startswith(_PNG_SIGNATURE):
                raise ThunderCupError(ErrorCode.EXPORT_INVALID)
            staged.write(capture.relative_path, content)
