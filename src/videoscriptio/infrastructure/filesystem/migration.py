"""D23: la carpeta de datos del nombre anterior se trae una sola vez, al abrir.

Se renombra, no se copia: está en el mismo disco, así que los modelos no se duplican y no puede
quedar a medias. Lo que dicen las preferencias no se toca, aunque nombre la carpeta anterior.
"""

from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

from videoscriptio.domain.errors import ErrorCode, VideoScriptioError

LEGACY_NAME = "ThunderCup"


def legacy_data_folder(current: Path) -> Path:
    """La carpeta anterior, junto a la actual. En Linux, de desarrollo, iba en minúsculas."""
    return current.with_name(LEGACY_NAME if sys.platform == "win32" else LEGACY_NAME.lower())


def migrate_data_folder(current: Path) -> None:
    """Renombra la carpeta anterior a `current`.

    No hace nada si `current` ya es una carpeta (se usa esa y la anterior no se toca) o si no hay
    anterior. Si no se puede, lanza el error y no cambia nada: nunca se parte de cero en silencio.
    """
    legacy = legacy_data_folder(current)
    if current.is_dir() or not os.path.lexists(legacy):
        return
    if _is_link(legacy):
        raise VideoScriptioError(ErrorCode.DATA_FOLDER_LINKED)
    # Algo que no es una carpeta ocupa el nombre nuevo, o el anterior no es una carpeta.
    if os.path.lexists(current) or not legacy.is_dir():
        raise VideoScriptioError(ErrorCode.DATA_FOLDER_BLOCKED)
    try:
        legacy.rename(current)
    except OSError as error:
        # Otra ventana del programa pudo traerla justo antes.
        if current.is_dir() and not os.path.lexists(legacy):
            return
        raise VideoScriptioError(ErrorCode.DATA_FOLDER_BLOCKED) from error


def _is_link(path: Path) -> bool:
    """Enlace simbólico o unión de Windows: no se sigue."""
    if path.is_symlink():
        return True
    if sys.platform == "win32":
        return path.lstat().st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT
    return False
