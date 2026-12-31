"""El instalador de un solo archivo: su receta, el compilador, FFmpeg fijado y el resguardo."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest

from tests.unit.test_packaging import ROOT, load_tool

build = load_tool("build")
RECIPE = ROOT / "packaging" / "videoscriptio.iss"


def recipe() -> str:
    """La receta sin sus comentarios."""
    lines = RECIPE.read_text("utf-8-sig").splitlines()
    return "\n".join(line for line in lines if not line.lstrip().startswith((";", "//")))


# --- Receta ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        "PrivilegesRequired=lowest",
        r'#define InstallDir "{localappdata}\Programs\VideoScriptio"',
        r'MessagesFile: "compiler:Languages\Spanish.isl"',
        "CloseApplications=no",
        "ChangesEnvironment=no",
    ],
)
def test_the_installer_is_per_user_in_spanish_and_does_not_close_programs(line):
    assert line in recipe()


def test_the_installer_touches_neither_the_path_nor_policies_nor_the_person_data():
    text = recipe().lower()
    for forbidden in ("[registry]", "powershell", "executionpolicy", "modelos", "preferencias"):
        assert forbidden not in text, forbidden
    # De la carpeta del usuario solo usa la de programas.
    assert re.findall(r"\{localappdata\}\\[a-z]+", text) == [r"{localappdata}\programs"]


def test_the_recipe_and_the_build_tool_agree_on_the_identifier_of_the_real_program():
    assert f'#define AppId "{{{build.REAL_APP_ID}"' in recipe()


def test_the_installer_is_named_after_the_version():
    assert build.setup_path().name == f"VideoScriptio-{build.version()}-instalador.exe"


def test_the_test_variant_shares_nothing_with_the_real_program(tmp_path):
    defines = build.variant_defines(tmp_path)
    assert build.REAL_APP_ID not in defines["AppId"]
    assert defines["AppName"] != "VideoScriptio"
    assert defines["ShortcutName"] != "VideoScriptio"
    for key in ("InstallDir", "DesktopDir", "MenuDir", "OutputDir"):
        assert Path(defines[key]).is_relative_to(tmp_path), key
    assert any(ord(letter) > 127 for letter in defines["InstallDir"])  # ruta con tildes
    assert " " in defines["InstallDir"]


def test_the_recipe_refuses_a_test_variant_that_would_use_real_folders():
    assert "#error" in recipe()


def test_a_change_in_the_real_installation_is_noticed():
    before = {"entrada": "0.2.3", "acceso": "a", "programa": "x"}
    assert build.changed_items(before, dict(before)) == []
    assert build.changed_items(before, before | {"acceso": "b"}) == ["acceso"]
    assert build.changed_items(before, {"entrada": "0.2.3"}) == ["acceso", "programa"]
    assert build.changed_items(before, before | {"nuevo": "1"}) == ["nuevo"]


# --- Compilador --------------------------------------------------------------------------------


def compiler_in(folder: Path) -> Path:
    compiler = folder / "Inno Setup 6" / "ISCC.exe"
    compiler.parent.mkdir(parents=True)
    compiler.write_bytes(b"x")
    return compiler


def test_the_compiler_is_searched_for_the_user_first_and_then_for_the_machine(tmp_path):
    environment = {
        "LOCALAPPDATA": str(tmp_path / "Local"),
        "ProgramFiles(x86)": str(tmp_path / "x86"),
    }
    machine = compiler_in(tmp_path / "x86")
    assert build.find_compiler(environment) == machine
    own = compiler_in(tmp_path / "Local" / "Programs")
    assert build.find_compiler(environment) == own


def test_without_the_compiler_the_build_stops_and_says_what_is_missing(tmp_path):
    with pytest.raises(build.BuildError, match="Inno Setup 6"):
        build.find_compiler({"LOCALAPPDATA": str(tmp_path)})


# --- FFmpeg fijado -----------------------------------------------------------------------------


def fake_ffmpeg(folder: Path, content: bytes = b"el bueno") -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    files = [folder / "ffmpeg.exe", folder / "ffprobe.exe"]
    for path in files:
        path.write_bytes(content)
    return files


def pinned(files: list[Path]) -> dict[str, str]:
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in files}


def banner(version: str):
    return lambda executable: f"{executable.stem} version {version}-essentials Copyright"


def test_the_pinned_ffmpeg_is_accepted(tmp_path):
    files = fake_ffmpeg(tmp_path)
    build.verify_ffmpeg(files, pinned(files), "9.0.1", banner("9.0.1"))


def test_the_repository_names_a_version_and_one_fingerprint_per_program():
    assert re.fullmatch(r"\d+(\.\d+)+", build.FFMPEG_VERSION)
    assert sorted(build.FFMPEG_SHA256) == ["ffmpeg.exe", "ffprobe.exe"]
    assert all(re.fullmatch(r"[0-9a-f]{64}", value) for value in build.FFMPEG_SHA256.values())
    assert f"| {build.FFMPEG_VERSION} " in (ROOT / "docs" / "inventario.md").read_text("utf-8")


def test_another_fingerprint_stops_the_build_without_running_the_program(tmp_path):
    files = fake_ffmpeg(tmp_path)
    expected = pinned(files)
    files[1].write_bytes(b"otro")

    def never(executable):
        raise AssertionError("no se ejecuta algo que no se reconoce")

    with pytest.raises(build.BuildError, match=r"ffprobe\.exe"):
        build.verify_ffmpeg(files, expected, "9.0.1", never)


def test_another_version_stops_the_build(tmp_path):
    files = fake_ffmpeg(tmp_path)
    with pytest.raises(build.BuildError, match=r"9\.0\.1"):
        build.verify_ffmpeg(files, pinned(files), "9.0.1", banner("9.0.12"))


@pytest.mark.parametrize("difference", ["sobra", "falta"])
def test_a_different_set_of_files_stops_the_build(tmp_path, difference):
    files = fake_ffmpeg(tmp_path)
    expected = pinned(files)
    if difference == "sobra":
        library = tmp_path / "avcodec.dll"
        library.write_bytes(b"x")
        files.append(library)
    else:
        files.pop()
    with pytest.raises(build.BuildError):
        build.verify_ffmpeg(files, expected, "9.0.1", banner("9.0.1"))


def test_the_build_copies_nothing_from_an_ffmpeg_with_another_fingerprint(tmp_path, monkeypatch):
    from videoscriptio.infrastructure.media import binaries

    found = binaries.MediaBinaries(*fake_ffmpeg(tmp_path / "otro"))
    monkeypatch.setattr(binaries, "locate_binaries", lambda *arguments: found)
    with pytest.raises(build.BuildError, match="SHA-256"):
        build.copy_media_binaries(tmp_path / "bin")
    assert not (tmp_path / "bin").exists()
