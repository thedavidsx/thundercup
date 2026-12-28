# -*- mode: python ; coding: utf-8 -*-
# Receta de PyInstaller: dos ejecutables en una misma carpeta (modo onedir, sin UPX).
#   VideoScriptio.exe        la aplicación, sin consola
#   videoscriptio-voz.exe    el proceso de voz que bootstrap/settings.py lanza junto a ella
# FFmpeg y ffprobe no se incluyen aquí: tools/build.py los copia a bin/ sin versionarlos.
# Se construye con: uv run python tools/build.py
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

ROOT = Path(SPECPATH).parent  # noqa: F821  (SPECPATH lo define PyInstaller)
SRC = ROOT / "src"
RESOURCES = SRC / "videoscriptio" / "presentation" / "resources"
ICON = RESOURCES / "VideoScriptio.ico"

# La aplicación no usa el motor de voz y el proceso de voz no usa la interfaz ni OpenCV:
# cada análisis deja fuera lo del otro para que no entre por un import dentro de una función.
VOICE_ENGINE = ["faster_whisper", "ctranslate2", "onnxruntime", "av", "tokenizers", "huggingface_hub"]
INTERFACE = ["PySide6", "shiboken6", "cv2", "reportlab", "PIL"]
UNUSED = ["tkinter", "pydoc_data"]

app = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "videoscriptio_app.py")],
    pathex=[str(SRC)],
    datas=[
        (str(path), "videoscriptio/presentation/resources")
        for path in RESOURCES.glob("*.*")
        if path.suffix in {".ico", ".svg"}
    ]
    # El PDF incrusta Vera y Vera Bold, que ReportLab trae como archivos y PyInstaller no copia.
    + collect_data_files("reportlab", includes=["fonts/Vera.ttf", "fonts/VeraBd.ttf"]),
    excludes=[*VOICE_ENGINE, *UNUSED],
)
voice = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "videoscriptio_voz.py")],
    pathex=[str(SRC)],
    # El modelo de detección de voz (Silero) viaja como archivo dentro de faster-whisper.
    datas=collect_data_files("faster_whisper", includes=["assets/*"]),
    excludes=[*INTERFACE, *UNUSED],
)

app_exe = EXE(  # noqa: F821
    PYZ(app.pure),  # noqa: F821
    app.scripts,
    [],
    exclude_binaries=True,
    name="VideoScriptio",
    console=False,
    icon=str(ICON),
    upx=False,
)
voice_exe = EXE(  # noqa: F821
    PYZ(voice.pure),  # noqa: F821
    voice.scripts,
    [],
    exclude_binaries=True,
    name="videoscriptio-voz",
    console=True,  # lee argumentos y escribe sus líneas por la salida estándar
    upx=False,
)

COLLECT(  # noqa: F821
    app_exe,
    app.binaries,
    app.datas,
    voice_exe,
    voice.binaries,
    voice.datas,
    strip=False,
    upx=False,
    name="VideoScriptio",
)
