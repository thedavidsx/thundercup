"""S01: qué se acepta como origen, antes de que lo vea ningún decodificador, y que cada
lectura posterior sea de ese mismo archivo."""

from __future__ import annotations

import re
import stat
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from videoscriptio.application.ports.media import ValidatedSource
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.media import Media

# Cualquier «esquema:» de dos letras o más (http:, file:, concat:, \\?\ se trata aparte).
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]+:")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_WINDOWS_DEVICE = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d|conin\$|conout\$)(\..*)?$", re.I)
_ISO_ATOMS = {b"ftyp", b"moov", b"mdat", b"free", b"skip", b"wide", b"pnot"}
_EBML = b"\x1a\x45\xdf\xa3"
_DRIVE_REMOTE = 4


def looks_like_video_container(header: bytes) -> bool:
    """Firma de MP4/MOV (ISO BMFF, QuickTime) o MKV/WebM (EBML)."""
    return header[:4] == _EBML or header[4:8] in _ISO_ATOMS


def _is_remote_or_device(source: str) -> bool:
    if source.startswith(("\\\\", "//")):  # UNC y espacios de nombres \\?\ y \\.\
        return True
    return bool(_SCHEME.match(source))


def _on_network_drive(path: Path) -> bool:
    if sys.platform != "win32":
        return False
    import ctypes

    return bool(ctypes.windll.kernel32.GetDriveTypeW(path.anchor) == _DRIVE_REMOTE)


def ensure_unchanged(media: Media) -> None:
    """El archivo sigue siendo el importado: mismo tamaño y misma fecha.

    No sigue enlaces: la ruta se guardó ya resuelta, así que un enlace en su lugar es otra cosa.
    """
    try:
        info = Path(media.source).lstat()
    except OSError as error:
        raise VideoScriptioError(ErrorCode.SOURCE_NOT_FOUND) from error
    imported = (media.size, media.modified_ns)
    if not stat.S_ISREG(info.st_mode) or (info.st_size, info.st_mtime_ns) != imported:
        raise VideoScriptioError(ErrorCode.SOURCE_CHANGED)


@contextmanager
def reading_source(media: Media) -> Iterator[None]:
    """Envuelve una lectura del video: comprueba antes y después que sea el importado.

    Lo leído de un archivo que cambió no sale del bloque. Si la lectura falla y el archivo cambió,
    se informa el cambio, que es la causa. Cancelar sigue siendo cancelar.
    """
    ensure_unchanged(media)
    try:
        yield
    except VideoScriptioError as error:
        if error.code is not ErrorCode.CANCELLED:
            ensure_unchanged(media)
        raise
    ensure_unchanged(media)


class LocalSourceValidator:
    def validate(self, source: str) -> ValidatedSource:
        if not source or _CONTROL.search(source):
            raise VideoScriptioError(ErrorCode.SOURCE_NOT_FOUND)
        if _is_remote_or_device(source):
            raise VideoScriptioError(ErrorCode.SOURCE_REMOTE)
        if sys.platform == "win32" and (
            ":" in source[2:] or _WINDOWS_DEVICE.match(Path(source).name)
        ):
            raise VideoScriptioError(ErrorCode.SOURCE_NOT_REGULAR)
        try:
            path = Path(source).resolve(strict=True)
        except (OSError, RuntimeError) as error:
            raise VideoScriptioError(ErrorCode.SOURCE_NOT_FOUND) from error
        # El enlace pudo llevar a otro sitio: se revisa también el destino real.
        if str(path).startswith(("\\\\", "//")) or _on_network_drive(path):
            raise VideoScriptioError(ErrorCode.SOURCE_REMOTE)
        try:
            info = path.stat()
            if not stat.S_ISREG(info.st_mode):
                raise VideoScriptioError(ErrorCode.SOURCE_NOT_REGULAR)
            if info.st_size == 0:
                raise VideoScriptioError(ErrorCode.SOURCE_EMPTY)
            with path.open("rb") as handle:
                header = handle.read(12)
        except OSError as error:
            raise VideoScriptioError(ErrorCode.SOURCE_NOT_READABLE) from error
        if not looks_like_video_container(header):
            raise VideoScriptioError(ErrorCode.SOURCE_UNSUPPORTED)
        return ValidatedSource(str(path), path.name, info.st_size, info.st_mtime_ns)
