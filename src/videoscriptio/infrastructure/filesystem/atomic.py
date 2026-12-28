"""S06: publicar solo archivos completos y nunca encima de otro."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from videoscriptio.domain.errors import ErrorCode, VideoScriptioError

_MAX_SUFFIX = 9999


class AtomicFileWriter:
    """Escribe en un temporal de la misma carpeta y lo publica con el nombre final.

    Si el nombre está ocupado usa «nombre (2)». La reserva con creación exclusiva evita la
    carrera entre comprobar y escribir.
    """

    def write_new(self, destination: str, content: bytes) -> str:
        target = Path(destination)
        if not target.is_absolute() or not target.parent.is_dir():
            raise VideoScriptioError(ErrorCode.DESTINATION_NOT_WRITABLE)
        try:
            descriptor, temporary = tempfile.mkstemp(prefix=".videoscriptio-", dir=target.parent)
        except OSError as error:
            raise VideoScriptioError(ErrorCode.DESTINATION_NOT_WRITABLE) from error
        reserved: Path | None = None
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            reserved = self._reserve(target)
            Path(temporary).replace(reserved)
        except OSError as error:
            if reserved is not None:
                reserved.unlink(missing_ok=True)
            raise VideoScriptioError(ErrorCode.DESTINATION_NOT_WRITABLE) from error
        finally:
            Path(temporary).unlink(missing_ok=True)
        return str(reserved)

    @staticmethod
    def _reserve(target: Path) -> Path:
        for number in range(1, _MAX_SUFFIX):
            name = target.name if number == 1 else f"{target.stem} ({number}){target.suffix}"
            candidate = target.with_name(name)
            # En Windows «x» sigue un enlace que apunta a la nada y crea su destino.
            if os.path.lexists(candidate):
                continue
            try:
                candidate.open("xb").close()
            except FileExistsError:
                continue
            return candidate
        raise VideoScriptioError(ErrorCode.DESTINATION_EXISTS)
