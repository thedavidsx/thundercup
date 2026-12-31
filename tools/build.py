"""Arma el paquete de Windows de VideoScriptio y prueba que arranca. Solo corre en Windows.

uv run python tools/build.py                         dist/VideoScriptio, su ZIP y su instalador
uv run python tools/build.py --solo-instalador       solo el instalador, sobre lo ya armado
uv run python tools/build.py --probar                prueba de humo del ZIP y de instalar.ps1
uv run python tools/build.py --probar --captura A.png   además guarda la ventana del ejecutable
uv run python tools/build.py --probar-instalador --capturas CARPETA   prueba del instalador
uv run python tools/build.py --probar-instalador --etapa actualizar   una sola etapa de esa prueba
uv run python tools/build.py --probar --desde ANTERIOR.zip   elige la versión a actualizar
uv run python tools/build.py --huellas               versión y SHA-256 del FFmpeg del equipo

La receta del programa está en packaging/videoscriptio.spec y la del instalador en
packaging/videoscriptio.iss, que necesita Inno Setup 6. FFmpeg y ffprobe no se versionan: se copian
a `bin/` desde los que el programa encuentra en este equipo, y solo si su versión y su SHA-256 son
los anotados aquí.

Las pruebas corren con un entorno sin Python, FFmpeg ni PowerShell en el PATH y con los datos de
usuario en una carpeta temporal. La del instalador usa una variante compilada de la misma receta,
con otro identificador, otro nombre y carpetas temporales. Las dos comprueban antes y después que
la instalación real del equipo no cambió. No exportan un video ni prueban la calidad de la voz.
"""

from __future__ import annotations

import argparse
import contextlib
import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import uuid
import zipfile
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path
from typing import NamedTuple, TypeVar

T = TypeVar("T")
ROOT = Path(__file__).parents[1]
DIST = ROOT / "dist"
BUILD = ROOT / "build"
NAME = "VideoScriptio"
APP = DIST / NAME
SPEC = ROOT / "packaging" / "videoscriptio.spec"
INSTALLER = ROOT / "packaging" / "instalar.ps1"
GUIDE = ROOT / "docs" / "guia_de_uso.md"
INVENTORY = ROOT / "docs" / "inventario.md"
SETUP_SCRIPT = ROOT / "packaging" / "videoscriptio.iss"
# El identificador con que Windows conoce al programa instalado. La receta usa el mismo.
REAL_APP_ID = "{B3C9A6F4-52D1-4E7B-9C3A-6F1D2E8A4B70}"
TEST_APP_PREFIX = "VideoScriptio-prueba-"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
# S10: el único FFmpeg que viaja en el paquete. Se cambia a propósito, mirando `--huellas`.
FFMPEG_VERSION = "9.0.1"
FFMPEG_SHA256 = {
    "ffmpeg.exe": "72a489eccd008c2ec2c0a5856c5c75bc3d8bbfa90166c4566865c246445e6aa3",
    "ffprobe.exe": "19202b23c0043f15ad1b7bce2344f406fd52bd6efd8f995ce02e7392a1cec52f",
}
SYSTEM32 = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32"
POWERSHELL = SYSTEM32 / "WindowsPowerShell" / "v1.0" / "powershell.exe"


class BuildError(RuntimeError):
    """El paquete no se puede armar: el mensaje dice qué falta o qué no coincide."""


# Lo que tiene que viajar dentro del paquete; cada patrón debe encontrar al menos un archivo.
EXPECTED_FILES = (
    "VideoScriptio.exe",
    "videoscriptio-voz.exe",
    "bin/ffmpeg.exe",
    "bin/ffprobe.exe",
    "instalar.ps1",
    "Guia_de_uso.txt",
    "Inventario.md",
    "_internal/videoscriptio/presentation/resources/VideoScriptio.ico",
    "_internal/PySide6/plugins/platforms/qwindows.dll",
    "_internal/PySide6/plugins/imageformats/qico.dll",  # sin él Qt no lee el icono
    "_internal/PySide6/plugins/multimedia/*.dll",  # el reproductor
    "_internal/reportlab/fonts/Vera.ttf",  # el PDF
    "_internal/reportlab/fonts/VeraBd.ttf",
    "_internal/faster_whisper/assets/*.onnx",  # la detección de voz
)
WINDOW_TITLE = NAME
MIN_WINDOW = (720, 480)  # el mínimo de la ventana principal; un aviso es más pequeño


def version() -> str:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]
    return str(project["version"])


def zip_path() -> Path:
    return DIST / f"{NAME}-{version()}-win64.zip"


def copy_text(source: Path, target: Path) -> None:
    """UTF-8 con marca y CRLF: PowerShell 5 y el Bloc de notas leen bien las tildes."""
    target.write_text(source.read_text("utf-8-sig"), encoding="utf-8-sig", newline="\r\n")


# --- Construcción ---------------------------------------------------------------------------


def resolve_launcher(path: Path) -> Path:
    """Chocolatey deja un lanzador y anota en NOMBRE.shim el programa real."""
    shim = path.with_suffix(".shim")
    if shim.is_file():
        for line in shim.read_text("utf-8-sig").splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "path":
                return Path(value.strip().strip('"'))
    return path


def describe_binary(
    executable: Path, environment: dict[str, str] | None = None
) -> tuple[bool, str]:
    """Versión, configuración y si la compilación es GPL, para el inventario (S10)."""
    result = subprocess.run(
        [str(executable), "-version"],
        env=environment, capture_output=True, text=True, timeout=60, check=False,
    )  # fmt: skip
    lines = result.stdout.splitlines()
    detail = [f"      {line}" for line in lines[:2]]
    if executable.stem == "ffmpeg":
        detail.append(
            f"      GPL: {'sí (--enable-gpl)' if '--enable-gpl' in result.stdout else 'no'}"
        )
        detail.append(f"      nonfree: {'sí' if '--enable-nonfree' in result.stdout else 'no'}")
    return result.returncode == 0 and bool(lines), "\n".join(detail)


def media_sources() -> list[Path]:
    """FFmpeg, ffprobe y sus bibliotecas, tal como están en este equipo."""
    from videoscriptio.bootstrap.settings import load_settings
    from videoscriptio.infrastructure.media.binaries import locate_binaries

    settings = load_settings()
    found = locate_binaries(settings.configured_binaries, None, settings.search_path)
    programs = [resolve_launcher(found.ffmpeg), resolve_launcher(found.ffprobe)]
    # Una compilación compartida de FFmpeg trae sus bibliotecas junto a los programas.
    return programs + sorted(programs[0].parent.glob("*.dll"))


def version_line(executable: Path) -> str:
    result = subprocess.run(
        [str(executable), "-version"], capture_output=True, text=True, timeout=60, check=False
    )
    return result.stdout.partition("\n")[0]


def file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while block := source.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def verify_ffmpeg(
    files: list[Path],
    expected: dict[str, str],
    expected_version: str,
    banner: Callable[[Path], str] = version_line,
) -> None:
    """S10: solo viaja el FFmpeg anotado en el repositorio. Nada se ejecuta antes de reconocerlo."""
    names = sorted(path.name for path in files)
    if names != sorted(expected):
        raise BuildError(f"FFmpeg trae {names} y se esperaba {sorted(expected)}.")
    for path in files:
        found = file_digest(path)
        if found != expected[path.name]:
            raise BuildError(
                f"{path.name} tiene SHA-256 {found} y se esperaba {expected[path.name]}."
            )
    for path in files:
        line = banner(path)
        if not re.match(rf"\w+ version {re.escape(expected_version)}(?![\w.])", line):
            raise BuildError(f"{path.name} no es la versión {expected_version}: {line!r}")


def copy_media_binaries(target: Path) -> None:
    files = media_sources()
    verify_ffmpeg(files, FFMPEG_SHA256, FFMPEG_VERSION)
    target.mkdir(parents=True, exist_ok=True)
    for source in files:
        shutil.copy2(source, target / source.name)
        print(f"  {source} -> {target / source.name}")
    print(describe_binary(files[0])[1])
    # Lo copiado es lo que viaja: se comprueba otra vez en su destino.
    verify_ffmpeg([target / path.name for path in files], FFMPEG_SHA256, FFMPEG_VERSION)


def show_fingerprints() -> None:
    """Versión y huellas del FFmpeg de este equipo, para revisar antes de cambiar las anotadas."""
    for path in media_sources():
        print(f"{path.name}  SHA-256 {file_digest(path)}")
        if path.suffix == ".exe":
            print(f"  {version_line(path)}")


def describe_archive(archive: Path) -> str:
    """Tamaño exacto y SHA-256 del paquete, para el informe y para quien lo reciba."""
    return f"  {archive.name}: {archive.stat().st_size} bytes, SHA-256 {file_digest(archive)}"


def make_zip() -> Path:
    target = zip_path()
    target.unlink(missing_ok=True)
    top = f"{NAME}-{version()}"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(APP.rglob("*")):
            if path.is_file():
                archive.write(path, f"{top}/{path.relative_to(APP).as_posix()}")
    return target


def setup_path() -> Path:
    return DIST / f"{NAME}-{version()}-instalador.exe"


def find_compiler(environment: Mapping[str, str]) -> Path:
    """ISCC.exe de Inno Setup 6: primero el instalado para el usuario y luego el del equipo."""
    roots = [
        Path(environment[variable]) / below
        for variable, below in (("LOCALAPPDATA", "Programs"), ("ProgramFiles(x86)", ""))
        if environment.get(variable)
    ]
    for root in roots:
        compiler = root / "Inno Setup 6" / "ISCC.exe"
        if compiler.is_file():
            return compiler
    raise BuildError(
        "Falta Inno Setup 6 (ISCC.exe). Instálalo para tu usuario o para el equipo y reintenta."
    )


def compile_setup(defines: dict[str, str]) -> Path:
    """Compila la receta. Devuelve el instalador."""
    compiler = find_compiler(os.environ)
    result = subprocess.run(
        [str(compiler), *(f"/D{key}={value}" for key, value in defines.items()), str(SETUP_SCRIPT)],
        capture_output=True, text=True, errors="replace", timeout=1500, check=False,
    )  # fmt: skip
    lines = (result.stdout + result.stderr).splitlines()
    for line in lines:
        if line.startswith(("Compiler engine version", "Warning", "Error", "Successful")):
            print(f"  {line}")
    if result.returncode != 0:
        print("\n".join(lines[-30:]))
        raise BuildError(f"Inno Setup no compiló el instalador (código {result.returncode}).")
    name = defines.get("OutputName", f"{NAME}-{version()}-instalador")
    return Path(defines["OutputDir"]) / f"{name}.exe"


def make_setup() -> Path:
    return compile_setup({"Version": version(), "SourceDir": str(APP), "OutputDir": str(DIST)})


def build() -> None:
    # Lo que puede impedir armar el paquete se sabe antes de gastar minutos.
    find_compiler(os.environ)
    verify_ffmpeg(media_sources(), FFMPEG_SHA256, FFMPEG_VERSION)
    print("== PyInstaller")
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         "--distpath", str(DIST), "--workpath", str(BUILD), str(SPEC)],
        cwd=ROOT,
        check=True,
    )  # fmt: skip
    print("== FFmpeg y ffprobe (se copian, no se versionan)")
    copy_media_binaries(APP / "bin")
    print("== Instalador, guía e inventario")
    copy_text(INSTALLER, APP / "instalar.ps1")
    copy_text(GUIDE, APP / "Guia_de_uso.txt")
    copy_text(INVENTORY, APP / "Inventario.md")
    print("== ZIP")
    archive = make_zip()
    print("== Instalador")
    build_setup()
    print(f"{APP}\n{archive} ({archive.stat().st_size / 1024**2:.0f} MB)")
    print(describe_archive(archive))


def build_setup() -> None:
    """El instalador de un archivo, desde la carpeta ya armada."""
    setup = make_setup()
    print(f"{setup} ({setup.stat().st_size / 1024**2:.0f} MB)")
    print(describe_archive(setup))


# --- Instalador por usuario -----------------------------------------------------------------


def powershell(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            str(POWERSHELL),
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            *arguments,
        ],
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )


def run_installer(
    script: Path, destination: Path, desktop: Path, menu: Path, *, remove: bool = False
) -> subprocess.CompletedProcess[str]:
    return powershell(
        "-File", str(script), "-Destino", str(destination), "-Escritorio", str(desktop),
        "-MenuInicio", str(menu), *(["-Quitar"] if remove else []),
    )  # fmt: skip


def powershell_text(command: str) -> str:
    """La salida de una orden, en UTF-8: sin esto las rutas con tildes llegan cambiadas."""
    result = subprocess.run(
        [str(POWERSHELL), "-NoProfile", "-NonInteractive", "-Command",
         "[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false; " + command],
        capture_output=True, text=True, encoding="utf-8", timeout=120, check=False,
    )  # fmt: skip
    return result.stdout.strip()


def shortcut_target(link: Path) -> str:
    command = f"(New-Object -ComObject WScript.Shell).CreateShortcut('{link}').TargetPath"
    return powershell_text(command)


# --- Resguardo de la instalación real -------------------------------------------------------


def registry_values(hive: int, key: str, view: int = 0) -> dict[str, str]:
    """Los valores de una clave del registro, o nada si no existe. Solo lee."""
    import winreg

    try:
        with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view) as opened:
            count = winreg.QueryInfoKey(opened)[1]
            return {
                name: str(value)
                for name, value, _ in (winreg.EnumValue(opened, i) for i in range(count))
            }
    except OSError:
        return {}


def folder_listing(folder: Path) -> str:
    """Huella de nombres, tamaños y fechas, sin abrir los archivos."""
    if not folder.exists():
        return "no existe"
    listing = [
        (path.relative_to(folder).as_posix(), path.stat().st_size, path.stat().st_mtime_ns)
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    ]
    return hashlib.sha256(repr(listing).encode()).hexdigest()


def real_installation() -> dict[str, str]:
    """La entrada de Windows, los accesos y la carpeta del programa de verdad. Solo se leen."""
    import winreg

    key = rf"{UNINSTALL_KEY}\{REAL_APP_ID}_is1"
    state = {
        "entrada de Windows del usuario": repr(registry_values(winreg.HKEY_CURRENT_USER, key)),
        "entrada de Windows del equipo": repr(
            registry_values(winreg.HKEY_LOCAL_MACHINE, key, winreg.KEY_WOW64_64KEY)
        ),
    }
    folders = powershell_text(
        "[Environment]::GetFolderPath('Desktop'); [Environment]::GetFolderPath('Programs')"
    ).splitlines()
    if len(folders) != 2:
        raise BuildError("No se pudieron ubicar el escritorio y el menú Inicio reales.")
    for where, folder in zip(("escritorio", "menú Inicio"), folders, strict=True):
        link = Path(folder) / f"{NAME}.lnk"
        state[f"acceso del {where}"] = file_digest(link) if link.is_file() else "no existe"
    program = Path(os.environ["LOCALAPPDATA"]) / "Programs" / NAME
    for suffix in ("", ".nuevo", ".anterior"):
        state[f"carpeta del programa{suffix}"] = folder_listing(Path(f"{program}{suffix}"))
    return state


def changed_items(before: dict[str, str], after: dict[str, str]) -> list[str]:
    return sorted(key for key in before.keys() | after.keys() if before.get(key) != after.get(key))


# --- Prueba de humo -------------------------------------------------------------------------


class Report:
    def __init__(self) -> None:
        self.failures: list[str] = []

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        print(f"  [{'ok' if ok else 'FALLÓ'}] {name}" + (f": {detail}" if detail else ""))
        if not ok:
            self.failures.append(name)
        return ok


def clean_environment(home: Path) -> dict[str, str]:
    """Sin Python ni FFmpeg en el PATH y con los datos de usuario en una carpeta temporal."""
    system = os.environ["SYSTEMROOT"]
    for name in ("Local", "Roaming", "Temp"):
        (home / name).mkdir(parents=True, exist_ok=True)
    return {
        "SYSTEMROOT": system,
        "SYSTEMDRIVE": os.environ.get("SYSTEMDRIVE", "C:"),
        "PATH": rf"{system}\System32",
        "USERPROFILE": os.environ.get("USERPROFILE", str(home)),
        "LOCALAPPDATA": str(home / "Local"),
        "APPDATA": str(home / "Roaming"),
        "TEMP": str(home / "Temp"),
        "TMP": str(home / "Temp"),
    }


def smoke_environment(report: Report, environment: dict[str, str]) -> None:
    path = environment["PATH"]
    names = ("python", "python3", "ffmpeg", "ffprobe", "uv", "git", "powershell", "pwsh")
    found = [name for name in names if shutil.which(name, path=path)]
    report.check(
        "el entorno de la prueba no ve Python, uv, Git, FFmpeg ni PowerShell",
        not found,
        ", ".join(found),
    )


def smoke_files(report: Report, folder: Path) -> None:
    missing = [pattern for pattern in EXPECTED_FILES if not any(folder.glob(pattern))]
    report.check("el paquete trae todo lo esperado", not missing, ", ".join(missing))
    manifest = (folder / f"{NAME}.exe").read_bytes()
    report.check(
        f"{NAME}.exe no pide elevar (asInvoker)",
        b'level="asInvoker"' in manifest and b"requireAdministrator" not in manifest,
    )
    elevated = bool(ctypes.windll.shell32.IsUserAnAdmin())
    print(f"  (esta sesión {'SÍ' if elevated else 'no'} es de administrador)")


def smoke_media_binaries(report: Report, folder: Path, environment: dict[str, str]) -> None:
    packaged = sorted((folder / "bin").iterdir())
    try:
        verify_ffmpeg(packaged, FFMPEG_SHA256, FFMPEG_VERSION)
        report.check(f"bin/ trae el FFmpeg {FFMPEG_VERSION} anotado en el repositorio", True)
    except BuildError as error:
        report.check("bin/ trae el FFmpeg anotado en el repositorio", False, str(error))
    for name in ("ffmpeg", "ffprobe"):
        ok, banner = describe_binary(folder / "bin" / f"{name}.exe", environment)
        report.check(f"bin/{name}.exe corre sin PATH", ok)
        print(banner)


def smoke_voice(report: Report, folder: Path, environment: dict[str, str], work: Path) -> None:
    from tests.support.synthetic_model import PHRASE
    from tests.support.synthetic_model import build as build_model

    model = build_model(work / "modelo")
    wav = work / "voz.wav"
    prepared = subprocess.run(
        [str(folder / "bin" / "ffmpeg.exe"), "-v", "error", "-y",
         "-i", str(ROOT / "tests" / "resources" / "voz.ogg"),
         "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)],
        env=environment, capture_output=True, text=True, timeout=120, check=False,
    )  # fmt: skip
    if not report.check(
        "bin/ffmpeg.exe prepara el audio", prepared.returncode == 0, prepared.stderr
    ):
        return
    # Los mismos ajustes que usa el producto con el modelo preciso: continuidad con el ejemplo de
    # arranque y vigilancia de la puntuación (el idioma lo fija el modelo en miniatura: inglés).
    settings = work / "voz.json"
    settings.write_text(
        json.dumps({"language": None, "threads": 2, "continuity": True, "opening": True}), "utf-8"
    )
    result = subprocess.run(
        [str(folder / "videoscriptio-voz.exe"), str(wav), str(model), str(settings)],
        env=environment, capture_output=True, text=True, timeout=900, check=False,
    )  # fmt: skip
    lines = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    spoken = "".join(line["text"] for line in lines if line["kind"] == "word").strip()
    ok = result.returncode == 0 and spoken == PHRASE and bool(lines) and lines[-1]["kind"] == "done"
    report.check("videoscriptio-voz.exe transcribe con el modelo sintético", ok, repr(spoken))
    if not ok:
        print(result.stderr[-2000:])


def _window_api() -> ctypes.WinDLL:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.EnumWindows.argtypes = [ctypes.c_void_p, wintypes.LPARAM]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowDC.argtypes = [wintypes.HWND]
    user32.GetWindowDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
    return user32


def windows_of(pids: set[int]) -> list[tuple[int, str, int, int]]:
    """Las ventanas visibles de unos procesos: (identificador, título, ancho, alto)."""
    user32 = _window_api()
    found: list[tuple[int, str, int, int]] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd: int, _: int) -> bool:
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value in pids and user32.IsWindowVisible(hwnd):
            title = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, title, 256)
            rect = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            size = (rect.right - rect.left, rect.bottom - rect.top)
            found.append((int(hwnd), title.value, *size))
        return True

    user32.EnumWindows(visit, 0)
    return found


def find_window(pid: int) -> tuple[int, int, int] | None:
    """La ventana principal de un proceso: (identificador, ancho, alto)."""
    for hwnd, title, width, height in windows_of({pid}):
        if title == WINDOW_TITLE and (width, height) >= MIN_WINDOW:
            return hwnd, width, height
    return None


def save_window(hwnd: int, width: int, height: int, target: Path) -> bool:
    """Guarda la ventana tal como la dibuja el programa. Falso si salió en blanco."""
    from PIL import Image

    class Header(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD), ("width", wintypes.LONG), ("height", wintypes.LONG),
            ("planes", wintypes.WORD), ("bits", wintypes.WORD), ("compression", wintypes.DWORD),
            ("image_size", wintypes.DWORD), ("x_pixels", wintypes.LONG),
            ("y_pixels", wintypes.LONG), ("colors", wintypes.DWORD),
            ("important", wintypes.DWORD),
        ]  # fmt: skip

    user32, gdi32 = _window_api(), ctypes.WinDLL("gdi32")
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.GetDIBits.argtypes = [
        wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
        ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT,
    ]  # fmt: skip
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    window_dc = user32.GetWindowDC(hwnd)
    memory = gdi32.CreateCompatibleDC(window_dc)
    bitmap = gdi32.CreateCompatibleBitmap(window_dc, width, height)
    gdi32.SelectObject(memory, bitmap)
    user32.PrintWindow(hwnd, memory, 2)  # 2: PW_RENDERFULLCONTENT
    header = Header(ctypes.sizeof(Header), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
    pixels = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(memory, bitmap, 0, height, pixels, ctypes.byref(header), 0)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(memory)
    user32.ReleaseDC(hwnd, window_dc)
    image = Image.frombuffer("RGBA", (width, height), pixels, "raw", "BGRA", 0, 1).convert("RGB")
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target)
    colors = image.resize((64, 64)).getcolors(64 * 64) or []
    return len(colors) > 8  # una ventana en blanco tiene 1 o 2


def smoke_window(
    report: Report, folder: Path, environment: dict[str, str], work: Path, capture: Path | None
) -> None:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # medidas en píxeles reales
    process = subprocess.Popen(
        [str(folder / f"{NAME}.exe")], env=environment, cwd=work,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    try:
        deadline, window = time.monotonic() + 90, None
        while time.monotonic() < deadline and process.poll() is None:
            if window := find_window(process.pid):
                break
            time.sleep(0.5)
        opened = report.check(
            f"{NAME}.exe abre su ventana principal",
            window is not None,
            f"{window[1]}x{window[2]}" if window else f"salió con código {process.poll()}",
        )
        if not opened or window is None:
            return
        time.sleep(3)  # deja terminar el primer dibujo
        report.check("sigue vivo tras abrir", process.poll() is None)
        if capture:
            drawn = save_window(*window, capture)
            report.check("captura de la ventana del ejecutable", drawn, str(capture))
    finally:
        process.kill()
        process.wait(timeout=30)
    log = environment["LOCALAPPDATA"]
    print(f"  (datos de la prueba en {log}: {sorted(p.name for p in Path(log).iterdir())})")


def smoke_installer(
    report: Report, folder: Path, environment: dict[str, str], work: Path, capture: Path | None
) -> None:
    destination, desktop, menu = work / "Programs" / NAME, work / "Desktop", work / "Menu"
    kept = Path(environment["LOCALAPPDATA"]) / NAME / "modelos" / "intacto.txt"
    kept.parent.mkdir(parents=True, exist_ok=True)
    kept.write_text("un modelo de la persona", "utf-8")
    result = run_installer(folder / "instalar.ps1", destination, desktop, menu)
    report.check("instalar.ps1 instala por usuario", result.returncode == 0, result.stderr.strip())
    exe = destination / f"{NAME}.exe"
    links = [desktop / f"{NAME}.lnk", menu / f"{NAME}.lnk"]
    report.check("lo instalado trae programa, voz y FFmpeg", all(
        (destination / name).is_file()
        for name in (f"{NAME}.exe", "videoscriptio-voz.exe", "bin/ffmpeg.exe", "bin/ffprobe.exe")
    ))  # fmt: skip
    report.check(
        "accesos al escritorio y al menú Inicio apuntan al programa",
        all(link.is_file() and shortcut_target(link) == str(exe) for link in links),
    )
    smoke_window(report, destination, environment, work, capture)
    removal = run_installer(folder / "instalar.ps1", destination, desktop, menu, remove=True)
    report.check("instalar.ps1 -Quitar", removal.returncode == 0, removal.stderr.strip())
    report.check(
        "quitar borra programa y accesos",
        not destination.exists() and not any(link.exists() for link in links),
    )
    report.check(
        "quitar no toca los modelos de la persona", kept.read_text("utf-8").startswith("un")
    )


def file_digests(folder: Path) -> dict[str, str]:
    """Ruta relativa y SHA-256 de cada archivo de una carpeta."""
    return {
        path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def intact(folder: Path, before: dict[str, str]) -> bool:
    """Cada archivo de `before` sigue ahí con el mismo contenido (puede haber archivos nuevos)."""
    now = file_digests(folder)
    return all(now.get(name) == digest for name, digest in before.items())


def previous_zip() -> Path | None:
    """El ZIP de la versión anterior que haya en dist/, con el nombre actual o el de antes."""
    from videoscriptio.infrastructure.filesystem.migration import LEGACY_NAME

    older = [
        path
        for name in (LEGACY_NAME, NAME)  # si hay de los dos, gana el del nombre actual
        for path in sorted(DIST.glob(f"{name}-*-win64.zip"))
        if path != zip_path()
    ]
    return older[-1] if older else None


def extract_package(archive: Path, target: Path) -> Path:
    """Descomprime un paquete y devuelve su carpeta. Rechaza rutas que salgan de `target`."""
    root = target.resolve()
    with zipfile.ZipFile(archive) as zipped:
        for name in zipped.namelist():
            if not (root / name).resolve().is_relative_to(root):
                raise ValueError(f"ruta fuera del destino en el ZIP: {name}")
        zipped.extractall(target)
    (top,) = list(target.iterdir())
    return top


def smoke_upgrade(
    report: Report, folder: Path, environment: dict[str, str], work: Path, previous: Path | None
) -> None:
    """Instala la versión anterior, deja datos de la persona, instala esta encima y compara.

    La anterior puede llevar todavía el nombre anterior: entonces debe quedar un solo programa,
    un solo juego de accesos y los datos en la carpeta nueva, idénticos.
    """
    from videoscriptio.infrastructure.filesystem.migration import LEGACY_NAME

    if previous is None:
        print("  (no hay un ZIP anterior en dist/: la actualización NO se probó)")
        return
    print(f"  (versión anterior: {previous.name})")
    old = extract_package(previous, work / "anterior")
    old_name = NAME if (old / f"{NAME}.exe").is_file() else LEGACY_NAME
    # Datos aparte: los pasos anteriores ya crearon la carpeta nueva y no habría qué traer.
    environment = clean_environment(work / "actualizacion")
    old_destination, destination = work / "Act" / old_name, work / "Act" / NAME
    desktop, menu = work / "Act-Escritorio", work / "Act-Menu"
    data = Path(environment["LOCALAPPDATA"]) / old_name
    current = Path(environment["LOCALAPPDATA"]) / NAME
    documents = work / "MisDocumentos"
    documents.mkdir(exist_ok=True)
    # Lo que la 0.1.0 deja en el equipo: preferencias y el modelo liviano en su carpeta propia.
    own_model = data / "modelos" / "faster-whisper-small-536b0662"
    own_model.mkdir(parents=True, exist_ok=True)
    for name, content in (("config.json", b"{}"), ("model.bin", b"m" * 4096)):
        (own_model / name).write_bytes(content)
    (data / "preferencias.json").write_text(
        json.dumps({"output_dir": str(documents), "speech_model_folder": ""}), "utf-8"
    )
    kept = file_digests(data)
    first = run_installer(old / "instalar.ps1", old_destination, desktop, menu)
    report.check("la versión anterior se instala", first.returncode == 0, first.stderr.strip())
    old_files = file_digests(old_destination)
    second = run_installer(folder / "instalar.ps1", destination, desktop, menu)
    report.check("instalar encima de la anterior", second.returncode == 0, second.stderr.strip())
    installed = file_digests(destination)
    report.check(
        "lo instalado es exactamente la versión nueva, sin restos de la anterior",
        installed == file_digests(folder),
        f"{len(set(old_files) - set(installed))} archivos de la anterior ya no están",
    )
    report.check(
        "el programa instalado cambió respecto de la anterior",
        installed.get(f"{NAME}.exe") != old_files.get(f"{old_name}.exe"),
    )
    if old_destination != destination:
        report.check("queda un solo programa instalado", not old_destination.exists())
    report.check("preferencias y modelos de la persona quedan idénticos", intact(data, kept))
    links = [desktop / f"{NAME}.lnk", menu / f"{NAME}.lnk"]
    report.check(
        "queda un solo juego de accesos y apunta al programa nuevo",
        [*desktop.glob("*.lnk"), *menu.glob("*.lnk")] == links
        and all(shortcut_target(link) == str(destination / f"{NAME}.exe") for link in links),
    )
    smoke_window(report, destination, environment, work, None)
    report.check(
        "al abrir, la versión nueva conserva preferencias y modelos", intact(current, kept)
    )
    if data != current:
        report.check("la carpeta de datos anterior se renombró", not data.exists())
    removal = run_installer(folder / "instalar.ps1", destination, desktop, menu, remove=True)
    report.check("la versión actualizada se quita", removal.returncode == 0, removal.stderr.strip())
    report.check("quitarla no toca preferencias ni modelos", intact(current, kept))


def smoke_zip(report: Report) -> None:
    archive = zip_path()
    if not archive.is_file():
        report.check("el ZIP existe", False, str(archive))
        return
    with zipfile.ZipFile(archive) as zipped:
        names = set(zipped.namelist())
        top = f"{NAME}-{version()}/"
        report.check("el ZIP no está dañado", zipped.testzip() is None)
        needed = (f"{NAME}.exe", "videoscriptio-voz.exe", "instalar.ps1", "bin/ffmpeg.exe")
        report.check("el ZIP trae programa, voz, instalador y FFmpeg",
                     all(top + name in names for name in needed))  # fmt: skip
        report.check("el ZIP no trae rutas absolutas ni ascensos",
                     all(not name.startswith(("/", "..")) and ".." not in name.split("/")
                         for name in names))  # fmt: skip
    print(f"  ({archive.name}: {archive.stat().st_size / 1024**2:.0f} MB)")
    print(describe_archive(archive))


# --- Prueba del instalador de un archivo -----------------------------------------------------
# Usa una variante de la misma receta con otro identificador, otro nombre y carpetas temporales:
# nada de lo que hace puede alcanzar al programa instalado de verdad.


def variant_defines(work: Path) -> dict[str, str]:
    home = work / "Usuario de prueba áéñ"
    return {
        "TestBuild": "1",
        "Version": version(),
        "SourceDir": str(APP),
        "AppId": f"{TEST_APP_PREFIX}{uuid.uuid4().hex[:8]}",
        "AppName": f"{NAME} Prueba",
        "ShortcutName": f"{NAME} Prueba",
        "InstallDir": str(home / "Local" / "Programs" / NAME),
        "DesktopDir": str(work / "Escritorio de prueba"),
        "MenuDir": str(work / "Menú de prueba"),
        "OutputDir": str(work / "instalador"),
        "OutputName": f"{NAME}-prueba",
        "Compression": "zip/1",  # solo para no esperar: el que se entrega va en lzma2
        "RunFlags": "unchecked",
    }


class Trial(NamedTuple):
    """La variante compilada y los lugares temporales donde trabaja."""

    setup: Path
    defines: dict[str, str]
    environment: dict[str, str]
    work: Path

    @property
    def target(self) -> Path:
        return Path(self.defines["InstallDir"])

    @property
    def staging(self) -> Path:
        return Path(f"{self.target}.nuevo")

    @property
    def data(self) -> Path:
        return Path(self.environment["LOCALAPPDATA"]) / NAME

    @property
    def links(self) -> list[Path]:
        name = f"{self.defines['ShortcutName']}.lnk"
        return [Path(self.defines["DesktopDir"]) / name, Path(self.defines["MenuDir"]) / name]

    def entry(self) -> dict[str, str]:
        import winreg

        key = rf"{UNINSTALL_KEY}\{self.defines['AppId']}_is1"
        return registry_values(winreg.HKEY_CURRENT_USER, key)

    def command(self, *options: str) -> list[str]:
        log = self.work / f"instalador-{time.monotonic_ns()}.log"
        return [str(self.setup), "/NORESTART", f"/LOG={log}", *options]

    def last_log(self) -> str:
        logs = sorted(self.work.glob("instalador-*.log"), key=lambda path: path.stat().st_mtime_ns)
        return logs[-1].read_text("utf-8-sig", errors="replace") if logs else ""

    def install(self) -> int:
        return subprocess.run(
            self.command("/VERYSILENT", "/SUPPRESSMSGBOXES"),
            env=self.environment, timeout=900, check=False,
        ).returncode  # fmt: skip

    def uninstaller(self) -> Path:
        """El que Windows tiene registrado, que es el que corre desde Configuración."""
        return Path(self.entry().get("UninstallString", "").strip('"'))

    def uninstall(self) -> int:
        """El desinstalador termina en una copia de sí mismo: se espera a que no quede."""
        uninstaller = self.uninstaller()
        if not uninstaller.is_file():
            print("  (Windows no tiene registrado un desinstalador que exista)")
            return 1
        log = self.work / f"desinstalador-{time.monotonic_ns()}.log"
        code = subprocess.run(
            [str(uninstaller), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/LOG={log}"],
            env=self.environment, timeout=600, check=False,
        ).returncode  # fmt: skip
        if code != 0:
            tail = log.read_text("utf-8-sig", errors="replace")[-1500:] if log.is_file() else ""
            print(f"  (el desinstalador salió con código {code})\n{tail}")
        deadline = time.monotonic() + 120
        while code == 0 and time.monotonic() < deadline:
            if not uninstaller.exists() and not self.entry():
                break
            time.sleep(0.5)
        return code


def is_setup_leftover(name: str) -> bool:
    """Un archivo que Inno Setup deja en la raíz de la carpeta: su desinstalador o un temporal."""
    return "/" not in name and (
        name.startswith("unins") or (name.startswith("is-") and name.endswith(".tmp"))
    )


def program_files(folder: Path) -> dict[str, str]:
    """Lo instalado, sin el desinstalador que Inno Setup agrega."""
    return {
        name: digest
        for name, digest in file_digests(folder).items()
        if not name.startswith("unins")
    }


def process_tree(root: int) -> set[int]:
    """El proceso y sus descendientes: el instalador abre su ventana desde un hijo."""

    class Entry(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
            ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
            ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
            ("name", wintypes.WCHAR * 260),
        ]  # fmt: skip

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot = kernel32.CreateToolhelp32Snapshot(2, 0)  # 2: procesos
    entry = Entry(size=ctypes.sizeof(Entry))
    parents: dict[int, int] = {}
    more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
    while more:
        parents[entry.pid] = entry.parent
        more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    kernel32.CloseHandle(snapshot)
    tree = {root}
    while found := {pid for pid, parent in parents.items() if parent in tree} - tree:
        tree |= found
    return tree


def kill_tree(process: subprocess.Popen[bytes]) -> None:
    """Corta de golpe un proceso lanzado por esta prueba, con sus hijos. Nunca otro."""
    if process.poll() is None:
        subprocess.run(
            [str(SYSTEM32 / "taskkill.exe"), "/T", "/F", "/PID", str(process.pid)],
            capture_output=True, timeout=60, check=False,
        )  # fmt: skip
    process.wait(timeout=60)


def wait_until(probe: Callable[[], T], seconds: float, pause: float = 0.2) -> T:
    """Repite la comprobación hasta que dé algo o se acabe el plazo."""
    deadline = time.monotonic() + seconds
    while not (found := probe()) and time.monotonic() < deadline:
        time.sleep(pause)
    return found


@contextmanager
def running_program(folder: Path, environment: dict[str, str]) -> Iterator[subprocess.Popen[bytes]]:
    """El programa abierto, con su ventana principal ya a la vista."""
    process = subprocess.Popen(
        [str(folder / f"{NAME}.exe")], env=environment,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    try:
        wait_until(lambda: find_window(process.pid) or process.poll() is not None, 90)
        time.sleep(3)
        yield process
    finally:
        process.kill()
        process.wait(timeout=30)


def capture_setup(
    report: Report, trial: Trial, captures: Path, name: str, options: tuple[str, ...], steps: list
) -> None:
    """Abre el instalador, captura cada ventana pedida, pulsa su botón y al final lo corta.

    Cada paso es (nombre del archivo, texto que debe aparecer, botón que se pulsa después).
    """
    process = subprocess.Popen(trial.command(*options), env=trial.environment)
    try:
        for file_name, wanted, button in steps:
            window = wait_until(lambda wanted=wanted: window_showing(process.pid, wanted), 600)
            label = f"aparece «{wanted}»" if wanted else "aparece su ventana"
            if not report.check(f"{name}: {label}", window is not None):
                return
            time.sleep(1)
            hwnd, width, height = window
            report.check(
                f"captura {file_name}", save_window(hwnd, width, height, captures / file_name)
            )
            if button:
                press(hwnd, button)
    finally:
        kill_tree(process)


def child_texts(hwnd: int) -> list[tuple[int, str]]:
    """Cada control de una ventana con su texto, aunque sea de otro proceso."""
    user32 = _window_api()
    user32.EnumChildWindows.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.LPARAM]
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, ctypes.c_void_p]
    found: list[tuple[int, str]] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(child: int, _: int) -> bool:
        if user32.IsWindowVisible(child):
            text = ctypes.create_unicode_buffer(1024)
            user32.SendMessageW(child, 0x000D, 1024, text)  # WM_GETTEXT
            found.append((int(child), text.value))
        return True

    user32.EnumChildWindows(hwnd, visit, 0)
    return found


def window_showing(pid: int, wanted: str) -> tuple[int, int, int] | None:
    """La ventana de un proceso, o de sus hijos, que muestra ese texto.

    Sin texto, cualquiera: los cuadros de diálogo de Windows no dejan leer el suyo desde fuera.
    """
    for hwnd, title, width, height in windows_of(process_tree(pid)):
        texts = (title, *(text for _, text in child_texts(hwnd)))
        if width > 200 and height > 100 and any(wanted in text for text in texts):
            return hwnd, width, height
    return None


def press(hwnd: int, button: str) -> None:
    user32 = _window_api()
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    for child, text in child_texts(hwnd):
        if text.replace("&", "") == button:
            user32.PostMessageW(child, 0x00F5, 0, 0)  # BM_CLICK


def seed_person_data(trial: Trial) -> tuple[dict[str, str], Path, dict[str, str]]:
    """Preferencias, un modelo y un documento de la persona, con sus huellas."""
    documents = trial.work / "Documentos de la persona"
    model = trial.data / "modelos" / "faster-whisper-small-536b0662"
    model.mkdir(parents=True, exist_ok=True)
    documents.mkdir(exist_ok=True)
    (model / "config.json").write_bytes(b"{}")
    (model / "model.bin").write_bytes(b"m" * 4096)
    (documents / "Reunión.pdf").write_bytes(b"un documento exportado")
    (trial.data / "preferencias.json").write_text(
        json.dumps({"output_dir": str(documents), "speech_model_folder": ""}), "utf-8"
    )
    return file_digests(trial.data), documents, file_digests(documents)


def check_installed(report: Report, trial: Trial) -> None:
    report.check(
        "lo instalado es exactamente el paquete, sin restos de otra copia",
        program_files(trial.target) == file_digests(APP)
        and not trial.staging.exists()
        and not Path(f"{trial.target}.anterior").exists(),
    )
    exe = str(trial.target / f"{NAME}.exe")
    report.check(
        "accesos al escritorio y al menú Inicio apuntan al programa",
        all(link.is_file() and shortcut_target(link) == exe for link in trial.links),
    )
    entry = trial.entry()
    report.check(
        "figura en la lista de programas de Windows del usuario, con su versión",
        entry.get("DisplayVersion") == version(),
        entry.get("DisplayName", ""),
    )
    uninstallers = sorted(path.name for path in trial.target.glob("unins*.exe"))
    report.check(
        "queda un solo desinstalador, el que Windows tiene registrado",
        uninstallers == [trial.uninstaller().name],
        ", ".join(uninstallers),
    )


def check_removed(report: Report, trial: Trial, shortcuts: list[Path]) -> None:
    report.check(
        "desinstalar borra programa, accesos y la entrada de Windows",
        not trial.target.exists()
        and not trial.staging.exists()
        and not any(link.exists() for link in shortcuts)
        and not trial.entry(),
    )


def setup_clean(report: Report, trial: Trial, capture: Path | None) -> None:
    kept, documents, written = seed_person_data(trial)
    report.check("se instala sin elevar ni preguntar", trial.install() == 0)
    check_installed(report, trial)
    smoke_window(
        report, trial.target, trial.environment, trial.work,
        capture / "programa-instalado.png" if capture else None,
    )  # fmt: skip
    smoke_voice(report, trial.target, trial.environment, trial.work)
    report.check("desinstalar termina bien", trial.uninstall() == 0)
    check_removed(report, trial, trial.links)
    setup_cut_first_time(report, trial)
    report.check(
        "preferencias, modelos y documentos quedan idénticos",
        intact(trial.data, kept) and file_digests(documents) == written,
    )


def setup_cut_first_time(report: Report, trial: Trial) -> None:
    """Un corte sin nada instalado antes: la corrida siguiente instala y no arrastra restos."""
    cut_while_copying(report, trial.command("/VERYSILENT", "/SUPPRESSMSGBOXES"), trial)
    report.check("cortado sin instalación previa, la siguiente instala", trial.install() == 0)
    check_installed(report, trial)
    with briefly_held(trial.target / f"{NAME}.exe", 4):
        code = trial.uninstall()
    report.check("un archivo tomado por un instante no impide desinstalar", code == 0)
    check_removed(report, trial, trial.links)


@contextmanager
def briefly_held(path: Path, seconds: float) -> Iterator[None]:
    """Otro proceso lee el archivo un momento, como un antivirus: no es el programa abierto."""
    handle = path.open("rb")
    release = threading.Timer(seconds, handle.close)
    release.start()
    try:
        yield
    finally:
        release.join()
        handle.close()


def setup_obsolete_ffmpeg(report: Report, trial: Trial, capture: Path | None) -> None:
    """La variable de FFmpeg apunta a una carpeta que no existe: el programa igual abre."""
    folder = r"C:\carpeta que ya no existe\ffmpeg"
    environment = trial.environment | {"VIDEOSCRIPTIO_FFMPEG_DIR": folder}
    report.check("se instala", trial.install() == 0)
    for attempt in (1, 2):
        with running_program(trial.target, environment) as process:
            windows = [w for w in windows_of({process.pid}) if w[1] == WINDOW_TITLE]
            main_open = find_window(process.pid) is not None
            if attempt == 1:
                report.check(
                    "abre la ventana principal y el aviso de la carpeta",
                    main_open and len(windows) == 2,
                    f"{len(windows)} ventanas",
                )
                if capture and len(windows) == 2:
                    hwnd, _, width, height = min(windows, key=lambda w: w[2] * w[3])
                    report.check(
                        "captura aviso-ffmpeg.png",
                        save_window(hwnd, width, height, capture / "aviso-ffmpeg.png"),
                    )
            else:
                report.check(
                    "al volver a abrir no repite el aviso", main_open and len(windows) == 1
                )
    saved = json.loads((trial.data / "preferencias.json").read_text("utf-8"))
    report.check("recuerda la carpeta de la que ya avisó",
                 saved.get("ignored_ffmpeg_folder") == folder)  # fmt: skip
    report.check("desinstalar termina bien", trial.uninstall() == 0)


def cut_while_copying(report: Report, command: list[str], trial: Trial) -> None:
    """Lanza un instalador y lo mata con la copia nueva a medias."""
    total = len(file_digests(APP))
    process = subprocess.Popen(
        command, env=trial.environment if command[0] != str(POWERSHELL) else None,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip

    def copied() -> int:
        return sum(1 for path in trial.staging.rglob("*") if path.is_file())

    try:
        wait_until(lambda: process.poll() is not None or copied() > 40, 600, 0.05)
    finally:
        kill_tree(process)
    done = copied()
    report.check("se cortó con la copia a medias", 0 < done < total, f"{done} de {total} archivos")


def setup_upgrade(report: Report, trial: Trial, previous: Path, capture: Path | None) -> None:
    """La versión anterior puesta con instalar.ps1, y esta encima, con cortes y programa abierto."""
    old = extract_package(previous, trial.work / "anterior")
    print(f"  (versión anterior: {previous.name})")
    kept, documents, written = seed_person_data(trial)
    desktop, menu = Path(trial.defines["DesktopDir"]), Path(trial.defines["MenuDir"])
    scripted = [desktop / f"{NAME}.lnk", menu / f"{NAME}.lnk"]
    first = run_installer(old / "instalar.ps1", trial.target, desktop, menu)
    report.check("la anterior se instala con su instalar.ps1", first.returncode == 0, first.stderr)
    before = file_digests(trial.target)
    exe = str(trial.target / f"{NAME}.exe")

    def previous_untouched(label: str) -> None:
        now = file_digests(trial.target)
        changed = changed_items(before, now)
        # Un corte puede dejar temporales del instalador; el programa es el resto.
        report.check(
            label,
            all(is_setup_leftover(name) for name in changed)
            and all(shortcut_target(link) == exe for link in scripted)
            and not trial.entry(),
            ", ".join(
                f"sobra {name} ({(trial.target / name).stat().st_size} bytes)"
                for name in changed
                if (trial.target / name).is_file()
            ),
        )

    with running_program(trial.target, trial.environment) as program:
        code = trial.install()
        report.check("con el programa abierto, el instalador no sigue", code != 0, f"código {code}")
        report.check("y dice por qué", "VideoScriptio está abierto" in trial.last_log())
        report.check("y no lo cierra", program.poll() is None)
        previous_untouched("con el programa abierto, la anterior queda entera")
        report.check("sin copia a medias", not trial.staging.exists())
        if capture:
            capture_setup(
                report, trial, capture, "aviso de programa abierto", ("/SILENT",),
                [("instalador-abierto.png", "", "")],
            )  # fmt: skip

    cut_while_copying(report, trial.command("/VERYSILENT", "/SUPPRESSMSGBOXES"), trial)
    previous_untouched("cortado el instalador, la anterior queda entera")
    smoke_window(report, trial.target, trial.environment, trial.work, None)

    payload = trial.work / "nuevo" / NAME
    shutil.copytree(APP, payload)
    cut_while_copying(
        report,
        [str(POWERSHELL), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-File", str(payload / "instalar.ps1"), "-Destino", str(trial.target),
         "-Escritorio", str(desktop), "-MenuInicio", str(menu)],
        trial,
    )  # fmt: skip
    previous_untouched("cortado instalar.ps1, la anterior queda entera")
    smoke_window(report, trial.target, trial.environment, trial.work, None)

    report.check("la corrida siguiente actualiza", trial.install() == 0)
    check_installed(report, trial)
    report.check(
        "los accesos de instalar.ps1 abren la versión nueva",
        all(shortcut_target(link) == exe for link in scripted),
    )
    report.check("preferencias y modelos quedan idénticos", intact(trial.data, kept))
    smoke_window(report, trial.target, trial.environment, trial.work, None)
    report.check("al abrir, la nueva conserva sus datos", intact(trial.data, kept))

    setup_over_setup(report, trial)

    report.check("desinstalar termina bien", trial.uninstall() == 0)
    check_removed(report, trial, [*trial.links])
    report.check(
        "preferencias, modelos y documentos quedan idénticos tras quitar",
        intact(trial.data, kept) and file_digests(documents) == written,
    )
    for link in scripted:  # los creó instalar.ps1: el desinstalador no los conoce
        link.unlink(missing_ok=True)


def setup_over_setup(report: Report, trial: Trial) -> None:
    """Sobre una instalación del propio instalador. El testigo muestra si la carpeta cambió."""
    witness = trial.target / "testigo de la anterior.txt"
    witness.write_text("sigue aquí", "utf-8")
    cut_while_copying(report, trial.command("/VERYSILENT", "/SUPPRESSMSGBOXES"), trial)
    report.check(
        "cortado al reinstalar, la instalada y su desinstalador quedan",
        witness.is_file() and trial.uninstaller().is_file() and bool(trial.entry()),
    )
    installed = file_digests(trial.target)
    with running_program(trial.target, trial.environment) as program:
        code = trial.uninstall()
        report.check("con el programa abierto no se desinstala", code != 0, f"código {code}")
        report.check("y no lo cierra", program.poll() is None)
    report.check(
        "no se borró nada", file_digests(trial.target) == installed and bool(trial.entry())
    )
    # Un corte entre los dos cambios de nombre: la anterior quedó apartada y no hay programa.
    trial.target.rename(f"{trial.target}.anterior")
    report.check("tras un corte entre cambios de nombre, se repara", trial.install() == 0)
    report.check("la carpeta se reemplazó entera", not witness.exists())
    check_installed(report, trial)


def setup_screens(report: Report, trial: Trial, capture: Path) -> None:
    """Las pantallas que ve la persona. No se pulsa «Finalizar»: se corta antes."""
    capture_setup(
        report, trial, capture, "asistente", (),
        [
            ("instalador-listo.png", "Listo para Instalar", "Instalar"),
            ("instalador-terminado.png", "Completando la instalación", ""),
        ],
    )  # fmt: skip
    if trial.uninstaller().is_file():
        report.check("desinstalar termina bien", trial.uninstall() == 0)


def forget_test_entries(app_id: str) -> None:
    """Si la prueba se cortó, no deja su entrada en la lista de programas."""
    import winreg

    if app_id.startswith(TEST_APP_PREFIX):
        with contextlib.suppress(OSError):
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, rf"{UNINSTALL_KEY}\{app_id}_is1")


def smoke_setup(previous: Path | None, capture: Path | None, only: str | None = None) -> int:
    report = Report()
    if not APP.is_dir() or not setup_path().is_file():
        print("No hay nada construido: corre primero `python tools/build.py`.")
        return 1
    print(describe_archive(setup_path()))
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    before = real_installation()
    present = [key for key, value in before.items() if value not in ("no existe", "{}")]
    print(f"  (instalación real que se vigila: {', '.join(present) or 'no hay'})")
    with tempfile.TemporaryDirectory(prefix="videoscriptio-instalador-") as temporary:
        work = Path(temporary).resolve()
        defines = variant_defines(work)
        try:
            print("== Variante de prueba", flush=True)
            setup = compile_setup(defines)
            environment = clean_environment(Path(defines["InstallDir"]).parents[2])
            trial = Trial(setup, defines, environment, work)
            stages: dict[str, tuple[str, Callable[[], None]]] = {
                "limpia": ("Instalar, abrir, transcribir y quitar",
                           lambda: setup_clean(report, trial, capture)),
                "ffmpeg": ("Carpeta de FFmpeg que ya no existe",
                           lambda: setup_obsolete_ffmpeg(report, trial, capture)),
            }  # fmt: skip
            if previous:
                stages["actualizar"] = (
                    "Actualizar",
                    lambda: setup_upgrade(report, trial, previous, capture),
                )
            else:
                print("  (no hay un ZIP anterior en dist/: la actualización NO se probó)")
            if capture:
                stages["pantallas"] = ("Pantallas", lambda: setup_screens(report, trial, capture))
            if only and only not in stages:
                raise BuildError(f"la etapa «{only}» necesita un ZIP anterior o --capturas")
            chosen = [stages[only]] if only else list(stages.values())
            environment_step = ("Entorno", lambda: smoke_environment(report, environment))
            for title, step in [environment_step, *chosen]:
                print(f"== {title}", flush=True)
                step()
        finally:
            forget_test_entries(defines["AppId"])
            changed = changed_items(before, real_installation())
            report.check("la instalación real no cambió", not changed, ", ".join(changed))
    print("\nPrueba del instalador en orden." if not report.failures
          else f"\nFallaron: {report.failures}")  # fmt: skip
    return 1 if report.failures else 0


def smoke(capture: Path | None, previous: Path | None) -> int:
    report = Report()
    if not APP.is_dir():
        print("No hay nada construido: corre primero `python tools/build.py`.")
        return 1
    before = real_installation()
    with tempfile.TemporaryDirectory(prefix="videoscriptio-humo-") as temporary:
        work = Path(temporary)
        environment = clean_environment(work / "usuario")
        for title, step in (
            ("Entorno", lambda: smoke_environment(report, environment)),
            ("Contenido", lambda: smoke_files(report, APP)),
            ("FFmpeg incluido", lambda: smoke_media_binaries(report, APP, environment)),
            ("Proceso de voz", lambda: smoke_voice(report, APP, environment, work)),
            ("Instalar, abrir y quitar",
             lambda: smoke_installer(report, APP, environment, work, capture)),
            ("Actualizar desde la versión anterior",
             lambda: smoke_upgrade(report, APP, environment, work, previous)),
            ("ZIP", lambda: smoke_zip(report)),
        ):  # fmt: skip
            print(f"== {title}", flush=True)
            step()
    changed = changed_items(before, real_installation())
    report.check("la instalación real no cambió", not changed, ", ".join(changed))
    print("\nPrueba de humo en orden." if not report.failures else f"\nFallaron: {report.failures}")
    return 1 if report.failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--probar", action="store_true", help="prueba de humo, sin construir")
    parser.add_argument("--captura", type=Path, help="guarda la ventana del ejecutable (PNG)")
    parser.add_argument(
        "--desde", type=Path, help="ZIP de la versión anterior (por defecto, el que haya en dist/)"
    )
    parser.add_argument(
        "--huellas", action="store_true", help="versión y SHA-256 del FFmpeg de este equipo"
    )
    parser.add_argument(
        "--solo-instalador", action="store_true", help="compila el instalador sobre lo ya armado"
    )
    parser.add_argument(
        "--probar-instalador", action="store_true", help="prueba del instalador de un archivo"
    )
    parser.add_argument("--capturas", type=Path, help="carpeta para las capturas del instalador")
    parser.add_argument(
        "--etapa",
        choices=("limpia", "ffmpeg", "actualizar", "pantallas"),
        help="una sola etapa de la prueba del instalador",
    )
    arguments = parser.parse_args()
    if sys.platform != "win32":
        print("El paquete es solo para Windows.")
        return 1
    sys.path.insert(0, str(ROOT))  # tests.support, para el modelo sintético
    try:
        if arguments.huellas:
            show_fingerprints()
        elif arguments.probar:
            return smoke(arguments.captura, arguments.desde or previous_zip())
        elif arguments.probar_instalador:
            return smoke_setup(
                arguments.desde or previous_zip(), arguments.capturas, arguments.etapa
            )
        elif arguments.solo_instalador:
            build_setup()
        else:
            build()
    except BuildError as error:
        print(f"No se armó el paquete: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
