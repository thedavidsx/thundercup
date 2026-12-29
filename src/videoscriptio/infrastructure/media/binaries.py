"""S02: los ejecutables se usan por ruta absoluta y desde un lugar conocido."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from videoscriptio.domain.errors import ErrorCode, VideoScriptioError


@dataclass(frozen=True, slots=True)
class MediaBinaries:
    ffmpeg: Path
    ffprobe: Path


def _pair_in(directory: Path) -> MediaBinaries | None:
    suffix = ".exe" if sys.platform == "win32" else ""
    ffmpeg, ffprobe = directory / f"ffmpeg{suffix}", directory / f"ffprobe{suffix}"
    if ffmpeg.is_file() and ffprobe.is_file():
        return MediaBinaries(ffmpeg.resolve(), ffprobe.resolve())
    return None


def locate_binaries(
    configured: Path | None, bundled: Path | None, search_path: str
) -> MediaBinaries:
    """Orden: carpeta configurada, la incluida con el programa y el PATH.

    Si hay carpeta configurada, manda: no se busca en otra parte. El PATH se recorre a mano
    porque `shutil.which` en Windows mira primero la carpeta actual.
    """
    if configured is not None:
        found = _pair_in(configured) if configured.is_absolute() else None
        if found is None:
            raise VideoScriptioError(ErrorCode.ENGINE_MISSING)
        return found
    if bundled is not None and (found := _pair_in(bundled)):
        return found
    # En Linux pueden estar en carpetas distintas; se exige cada uno en una ruta absoluta.
    names = ("ffmpeg.exe", "ffprobe.exe") if sys.platform == "win32" else ("ffmpeg", "ffprobe")
    located: list[Path] = []
    for name in names:
        for entry in search_path.split(os.pathsep):
            candidate = Path(entry) / name
            if entry and Path(entry).is_absolute() and candidate.is_file():
                located.append(candidate.resolve())
                break
    if len(located) != 2:
        raise VideoScriptioError(ErrorCode.ENGINE_MISSING)
    return MediaBinaries(*located)
