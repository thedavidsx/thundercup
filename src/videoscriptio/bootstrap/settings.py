"""Configuración del equipo. Se lee una vez, al arrancar."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QStandardPaths

from videoscriptio.application.captures.extract_captures import CaptureLimits
from videoscriptio.infrastructure.image_processing.changes import Thresholds
from videoscriptio.infrastructure.media.limits import MediaLimits


@dataclass(frozen=True, slots=True)
class Settings:
    data_dir: Path
    output_dir: Path
    configured_binaries: Path | None
    bundled_binaries: Path | None
    search_path: str
    voice_worker: tuple[str, ...]
    voice_threads: int
    voice_memory: int = 6 * 1024**3
    voice_timeout_s: float = 24 * 60 * 60
    media_limits: MediaLimits = field(default_factory=MediaLimits)
    change_thresholds: Thresholds = field(default_factory=Thresholds)
    capture_limits: CaptureLimits = field(default_factory=CaptureLimits)
    synced_folders: tuple[Path, ...] = ()


def synced_folders(environment: Mapping[str, str]) -> tuple[Path, ...]:
    """Las carpetas que OneDrive declara sincronizar. No se detectan otros servicios."""
    names = ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")
    declared = (Path(environment.get(name, "")) for name in names)
    return tuple(dict.fromkeys(folder for folder in declared if folder.is_absolute()))


def _data_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / "VideoScriptio"
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "videoscriptio"


def _documents_dir() -> Path:
    # Qt resuelve la carpeta real aunque esté redirigida, por ejemplo a OneDrive.
    location = QStandardPaths.StandardLocation.DocumentsLocation
    return Path(QStandardPaths.writableLocation(location) or Path.home())


def _voice_worker() -> tuple[str, ...]:
    if getattr(sys, "frozen", False):
        suffix = ".exe" if sys.platform == "win32" else ""
        return (str(Path(sys.executable).with_name(f"videoscriptio-voz{suffix}")),)
    # -I: ignora PYTHONPATH y la carpeta actual.
    return (sys.executable, "-I", "-m", "videoscriptio.infrastructure.transcription.worker")


def load_settings() -> Settings:
    configured = os.environ.get("VIDEOSCRIPTIO_FFMPEG_DIR")
    # En el ejecutable empaquetado los binarios viajan en «bin», junto al programa.
    bundled = Path(sys.executable).parent / "bin" if getattr(sys, "frozen", False) else None
    return Settings(
        data_dir=_data_dir(),
        output_dir=_documents_dir() / "VideoScriptio",
        configured_binaries=Path(configured) if configured else None,
        bundled_binaries=bundled,
        search_path=os.environ.get("PATH", ""),
        voice_worker=_voice_worker(),
        # Deja la mitad de los núcleos para la interfaz y lo demás del equipo.
        voice_threads=max(1, min(8, (os.cpu_count() or 2) // 2)),
        synced_folders=synced_folders(os.environ),
    )
