"""ZIP reproducible (S07): solo lo que quedó escrito, con orden y fecha fijos."""

from __future__ import annotations

import io
import zipfile

from videoscriptio.application.exports.document import ExportDocument, ExportFormat
from videoscriptio.application.exports.names import is_safe_part
from videoscriptio.application.ports.exports import ImageSource, StagedExport
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError

_FIXED_DATE = (1980, 1, 1, 0, 0, 0)  # el mínimo que admite el formato
_UNIX_FILE = 0o100644 << 16
_UNIX = 3  # el mismo «sistema de origen» en Windows y en Linux
_LEVEL = 6


class ZipExporter:
    format = ExportFormat.ZIP

    def export(self, document: ExportDocument, images: ImageSource, staged: StagedExport) -> None:
        # Lista explícita: lo que los otros formatos dejaron en la carpeta temporal y nada más.
        # El video, las imágenes descartadas y los registros nunca llegan ahí.
        paths = staged.written()
        if not paths:
            raise VideoScriptioError(ErrorCode.EXPORT_EMPTY)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=_LEVEL) as archive:
            for path in paths:  # ya viene ordenada
                if not all(is_safe_part(part) for part in path.split("/")):
                    raise VideoScriptioError(ErrorCode.EXPORT_INVALID)
                info = zipfile.ZipInfo(path, _FIXED_DATE)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = _UNIX
                info.external_attr = _UNIX_FILE
                archive.writestr(info, staged.read(path), zipfile.ZIP_DEFLATED, _LEVEL)
        staged.write(document.file_name(ExportFormat.ZIP), buffer.getvalue())
