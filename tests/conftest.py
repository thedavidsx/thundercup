from __future__ import annotations

import os
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from videoscriptio.bootstrap.settings import Settings, load_settings
from videoscriptio.infrastructure.media.binaries import MediaBinaries, locate_binaries
from videoscriptio.infrastructure.media.limits import MediaLimits

if os.name != "nt":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

FPS = 30


@pytest.fixture(scope="session")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    """Configuración real, con los datos en una carpeta de prueba."""
    root = tmp_path_factory.mktemp("datos")
    return replace(load_settings(), data_dir=root / "datos", output_dir=root / "salida")


@pytest.fixture(scope="session")
def binaries(settings: Settings) -> MediaBinaries:
    return locate_binaries(
        settings.configured_binaries, settings.bundled_binaries, settings.search_path
    )


@pytest.fixture(scope="session")
def limits() -> MediaLimits:
    return MediaLimits()


@pytest.fixture(scope="session")
def make_video(binaries: MediaBinaries, tmp_path_factory: pytest.TempPathFactory):
    """Fabrica videos sintéticos con FFmpeg. El número de cuadro va codificado en la imagen."""
    root = tmp_path_factory.mktemp("videos")

    def make(name: str, *arguments: str) -> Path:
        target = root / name
        if not target.exists():
            subprocess.run(
                [str(binaries.ffmpeg), "-v", "error", "-y", *arguments, str(target)],
                check=True,
                timeout=120,
            )
        return target

    return make


# Franja inferior de 16 celdas: el número de cuadro en binario. Resiste la compresión con pérdida.
FRAME_CODE = (
    "geq=lum='if(gte(Y,H-24),if(mod(floor(N/pow(2,floor(X/20))),2),235,16),"
    "{background})':cb=128:cr=128"
)


@pytest.fixture(scope="session")
def scenes_video(make_video) -> Path:
    """30 s a 30 fps, escenas distintas desde 0, 10 y 20 s, y un tono de audio."""
    background = "if(lt(N,300),40+X/4,if(lt(N,600),200-Y/2,60+100*mod(floor(X/40)+floor(Y/40),2)))"
    return make_video(
        "tres escenas ñandú.mp4",
        "-f", "lavfi", "-i", f"color=size=320x240:rate={FPS}:duration=30",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=16000:duration=30",
        "-vf", FRAME_CODE.format(background=background),
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-g", "90",
        "-c:a", "aac", "-shortest",
    )  # fmt: skip
