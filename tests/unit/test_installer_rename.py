"""El instalador sobre un equipo que ya tenía ThunderCup: queda un programa y no se pierde nada."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.unit.test_packaging import load_tool, program_folder, windows_only

pytestmark = windows_only
build = load_tool("build")


def shortcut(link: Path, target: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    command = (
        f"$a = (New-Object -ComObject WScript.Shell).CreateShortcut('{link}'); "
        f"$a.TargetPath = '{target}'; $a.Save()"
    )
    result = build.powershell("-Command", command)
    assert result.returncode == 0, result.stderr


def names(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


@pytest.fixture
def machine(tmp_path):
    """Un paquete nuevo descomprimido y la versión anterior instalada, con accesos y datos."""
    payload = tmp_path / "ZIP" / "VideoScriptio-0"
    program_folder(payload, "VideoScriptio", "videoscriptio-voz")
    build.copy_text(build.INSTALLER, payload / "instalar.ps1")
    seen = SimpleNamespace(
        payload=payload,
        programs=tmp_path / "Programs",
        old=tmp_path / "Programs" / "ThunderCup",
        new=tmp_path / "Programs" / "VideoScriptio",
        desktop=tmp_path / "Escritorio",
        menu=tmp_path / "Menu",
        data=tmp_path / "Local" / "ThunderCup" / "preferencias.json",
    )
    seen.data.parent.mkdir(parents=True)
    seen.data.write_text("de la persona", "utf-8")
    program_folder(seen.old, "ThunderCup", "thundercup-voz")
    for folder in (seen.desktop, seen.menu):
        shortcut(folder / "ThunderCup.lnk", seen.old / "ThunderCup.exe")
    return seen


def install(machine, *, remove: bool = False):
    return build.run_installer(
        machine.payload / "instalar.ps1", machine.new, machine.desktop, machine.menu, remove=remove
    )


def the_old_one_still_works(machine) -> None:
    assert (machine.old / "ThunderCup.exe").is_file()
    assert (machine.old / "bin" / "ffmpeg.exe").is_file()
    for folder in (machine.desktop, machine.menu):
        target = build.shortcut_target(folder / "ThunderCup.lnk")
        assert target == str(machine.old / "ThunderCup.exe")


def test_it_leaves_one_program_and_one_set_of_shortcuts(machine):
    result = install(machine)
    assert result.returncode == 0, result.stderr
    assert names(machine.programs) == ["VideoScriptio"]  # tampoco quedan restos a medio borrar
    assert names(machine.desktop) == names(machine.menu) == ["VideoScriptio.lnk"]
    assert machine.data.read_text("utf-8") == "de la persona"


def test_if_the_copy_fails_the_old_program_keeps_working(machine):
    import msvcrt

    with (machine.payload / "bin" / "ffmpeg.exe").open("r+b") as busy:
        msvcrt.locking(busy.fileno(), msvcrt.LK_NBLCK, 1)
        result = install(machine)
        busy.seek(0)
        msvcrt.locking(busy.fileno(), msvcrt.LK_UNLCK, 1)
    assert result.returncode != 0
    assert not machine.new.exists()
    the_old_one_still_works(machine)


def test_a_copy_that_arrives_incomplete_is_not_accepted(machine):
    # Un Copy-Item que dice haber terminado bien, pero deja un archivo afuera.
    command = (
        "function Copy-Item { param($Path, $Destination, [switch]$Recurse, [switch]$Force) "
        "Microsoft.PowerShell.Management\\Copy-Item -Path $Path -Destination $Destination "
        "-Recurse -Force; Remove-Item -LiteralPath (Join-Path $Destination 'bin\\ffmpeg.exe') }; "
        f"& '{machine.payload / 'instalar.ps1'}' -Destino '{machine.new}' "
        f"-Escritorio '{machine.desktop}' -MenuInicio '{machine.menu}'"
    )
    result = build.powershell("-Command", command)
    assert result.returncode != 0
    assert "ffmpeg.exe" in result.stderr
    assert not machine.new.exists()
    the_old_one_still_works(machine)


def test_an_old_program_in_use_stays_whole_until_the_next_run(machine):
    with (machine.old / "_internal" / "lib.dll").open("rb"):
        result = install(machine)
        assert result.returncode == 0, result.stderr
        assert "No se pudo quitar ThunderCup" in result.stdout
        assert (machine.new / "VideoScriptio.exe").is_file()
        the_old_one_still_works(machine)
    assert install(machine).returncode == 0
    assert names(machine.programs) == ["VideoScriptio"]
    assert names(machine.desktop) == names(machine.menu) == ["VideoScriptio.lnk"]


def test_a_folder_that_is_not_the_old_program_is_left_alone(machine):
    (machine.old / "ThunderCup.exe").unlink()
    (machine.old / "tesoro.txt").write_text("de otra cosa", "utf-8")
    result = install(machine)
    assert result.returncode == 0, result.stderr
    assert (machine.old / "tesoro.txt").read_text("utf-8") == "de otra cosa"
    assert (machine.old / "bin" / "ffmpeg.exe").is_file()
    assert (machine.desktop / "ThunderCup.lnk").is_file()


def test_a_linked_old_folder_is_not_followed(machine, tmp_path):
    import _winapi

    elsewhere = tmp_path / "en otro lugar"
    machine.old.rename(elsewhere)
    _winapi.CreateJunction(str(elsewhere), str(machine.old))
    before = build.file_digests(elsewhere)
    result = install(machine)
    assert result.returncode == 0, result.stderr
    assert build.file_digests(elsewhere) == before
    assert machine.old.exists()


def test_only_the_shortcuts_that_opened_the_old_program_are_removed(machine, tmp_path):
    shortcut(machine.menu / "ThunderCup.lnk", tmp_path / "otro" / "ThunderCup.exe")
    assert install(machine).returncode == 0
    assert names(machine.desktop) == ["VideoScriptio.lnk"]
    assert names(machine.menu) == ["ThunderCup.lnk", "VideoScriptio.lnk"]


def test_removing_the_new_program_does_not_touch_the_old_one(machine):
    result = install(machine, remove=True)
    assert result.returncode == 0, result.stderr
    the_old_one_still_works(machine)
    assert machine.data.read_text("utf-8") == "de la persona"
