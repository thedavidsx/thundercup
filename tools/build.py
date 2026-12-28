"""Arma el paquete de Windows de VideoScriptio y prueba que arranca. Solo corre en Windows.

uv run python tools/build.py                         construye dist/VideoScriptio y su ZIP
uv run python tools/build.py --probar                prueba de humo sobre lo ya construido
uv run python tools/build.py --probar --captura A.png   además guarda la ventana del ejecutable
uv run python tools/build.py --probar --desde ANTERIOR.zip   prueba también la actualización

La receta está en packaging/videoscriptio.spec. FFmpeg y ffprobe no se versionan: se copian a `bin/`
desde los mismos que el programa encuentra en este equipo.

La prueba de humo corre con un entorno sin Python ni FFmpeg en el PATH y con los datos de usuario
en una carpeta temporal. Comprueba que la ventana abre, que el proceso de voz transcribe con el
modelo sintético de tests/support, que el instalador por usuario instala y quita, que instalar
encima de la versión anterior (la que haya en dist/) conserva preferencias y modelos, y que el ZIP
está sano. No exporta un video ni prueba la calidad de la voz.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import zipfile
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).parents[1]
DIST = ROOT / "dist"
BUILD = ROOT / "build"
NAME = "VideoScriptio"
APP = DIST / NAME
SPEC = ROOT / "packaging" / "videoscriptio.spec"
INSTALLER = ROOT / "packaging" / "instalar.ps1"
GUIDE = ROOT / "docs" / "guia_de_uso.md"
INVENTORY = ROOT / "docs" / "inventario.md"
POWERSHELL = (
    Path(os.environ.get("SYSTEMROOT", r"C:\Windows"))
    / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
)  # fmt: skip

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


def copy_media_binaries(target: Path) -> None:
    from videoscriptio.bootstrap.settings import load_settings
    from videoscriptio.infrastructure.media.binaries import locate_binaries

    settings = load_settings()
    found = locate_binaries(settings.configured_binaries, None, settings.search_path)
    target.mkdir(parents=True, exist_ok=True)
    for source in (resolve_launcher(found.ffmpeg), resolve_launcher(found.ffprobe)):
        shutil.copy2(source, target / source.name)
        print(f"  {source} -> {target / source.name}")
        print(describe_binary(source)[1])
    # Una compilación compartida de FFmpeg trae sus bibliotecas junto a los programas.
    for library in sorted(resolve_launcher(found.ffmpeg).parent.glob("*.dll")):
        shutil.copy2(library, target / library.name)


def describe_archive(archive: Path) -> str:
    """Tamaño exacto y SHA-256 del ZIP, para el informe y para quien lo reciba."""
    digest = hashlib.sha256()
    with archive.open("rb") as source:
        while block := source.read(1024 * 1024):
            digest.update(block)
    return f"  {archive.name}: {archive.stat().st_size} bytes, SHA-256 {digest.hexdigest()}"


def make_zip() -> Path:
    target = zip_path()
    target.unlink(missing_ok=True)
    top = f"{NAME}-{version()}"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(APP.rglob("*")):
            if path.is_file():
                archive.write(path, f"{top}/{path.relative_to(APP).as_posix()}")
    return target


def build() -> None:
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
    print(f"{APP}\n{archive} ({archive.stat().st_size / 1024**2:.0f} MB)")
    print(describe_archive(archive))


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


def shortcut_target(link: Path) -> str:
    command = f"(New-Object -ComObject WScript.Shell).CreateShortcut('{link}').TargetPath"
    return powershell("-Command", command).stdout.strip()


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
    found = [name for name in ("python", "python3", "ffmpeg", "ffprobe", "uv")
             if shutil.which(name, path=path)]  # fmt: skip
    report.check("el entorno de la prueba no ve Python, uv ni FFmpeg", not found, ", ".join(found))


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


def find_window(pid: int) -> tuple[int, int, int] | None:
    """La ventana principal de un proceso: (identificador, ancho, alto)."""
    user32 = _window_api()
    found: list[tuple[int, int, int]] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd: int, _: int) -> bool:
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            title = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, title, 256)
            rect = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            size = (rect.right - rect.left, rect.bottom - rect.top)
            if title.value == WINDOW_TITLE and size >= MIN_WINDOW:
                found.append((int(hwnd), *size))
        return True

    user32.EnumWindows(visit, 0)
    return found[0] if found else None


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


def smoke(capture: Path | None, previous: Path | None) -> int:
    report = Report()
    if not APP.is_dir():
        print("No hay nada construido: corre primero `python tools/build.py`.")
        return 1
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
    print("\nPrueba de humo en orden." if not report.failures else f"\nFallaron: {report.failures}")
    return 1 if report.failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--probar", action="store_true", help="prueba de humo, sin construir")
    parser.add_argument("--captura", type=Path, help="guarda la ventana del ejecutable (PNG)")
    parser.add_argument(
        "--desde", type=Path, help="ZIP de la versión anterior (por defecto, el que haya en dist/)"
    )
    arguments = parser.parse_args()
    if sys.platform != "win32":
        print("El paquete es solo para Windows.")
        return 1
    sys.path.insert(0, str(ROOT))  # tests.support, para el modelo sintético
    if arguments.probar:
        return smoke(arguments.captura, arguments.desde or previous_zip())
    build()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
