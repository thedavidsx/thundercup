"""`instalar.ps1` arma la copia nueva aparte: un corte o una falla dejan la versión anterior."""

from __future__ import annotations

import subprocess
from types import SimpleNamespace

import pytest

from tests.unit.test_installer_rename import shortcut
from tests.unit.test_packaging import load_tool, program_folder, windows_only

pytestmark = windows_only
build = load_tool("build")

REAL_CMDLET = "Microsoft.PowerShell.Management\\"


@pytest.fixture
def machine(tmp_path):
    """La versión anterior instalada y un paquete nuevo descomprimido."""
    payload = tmp_path / "ZIP" / "VideoScriptio-9"
    program_folder(payload, "VideoScriptio", "videoscriptio-voz")
    (payload / "VideoScriptio.exe").write_bytes(b"nueva")
    for number in range(5):
        (payload / "_internal" / f"modulo{number}.dll").write_bytes(b"nueva")
    build.copy_text(build.INSTALLER, payload / "instalar.ps1")
    seen = SimpleNamespace(
        payload=payload,
        programs=tmp_path / "Programas de María",
        desktop=tmp_path / "Escritorio",
        menu=tmp_path / "Menu",
    )
    seen.installed = seen.programs / "VideoScriptio"
    program_folder(seen.installed, "VideoScriptio", "videoscriptio-voz")
    for folder in (seen.desktop, seen.menu):
        shortcut(folder / "VideoScriptio.lnk", seen.installed / "VideoScriptio.exe")
    seen.before = build.file_digests(seen.installed)
    return seen


def install(machine, *, remove: bool = False):
    return build.run_installer(
        machine.payload / "instalar.ps1", machine.installed, machine.desktop, machine.menu,
        remove=remove,
    )  # fmt: skip


def install_with(machine, override: str) -> subprocess.CompletedProcess[str]:
    """Corre el instalador con un cmdlet reemplazado, para provocar la falla."""
    command = (
        f"{override}; & '{machine.payload / 'instalar.ps1'}' -Destino '{machine.installed}' "
        f"-Escritorio '{machine.desktop}' -MenuInicio '{machine.menu}'"
    )
    return build.powershell("-Command", command)


def names(folder) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


def the_previous_version_is_whole(machine) -> None:
    assert build.file_digests(machine.installed) == machine.before
    for folder in (machine.desktop, machine.menu):
        target = build.shortcut_target(folder / "VideoScriptio.lnk")
        assert target == str(machine.installed / "VideoScriptio.exe")


def the_new_version_is_installed(machine) -> None:
    assert build.file_digests(machine.installed) == build.file_digests(machine.payload)
    assert names(machine.programs) == ["VideoScriptio"]


def test_an_update_replaces_the_program_and_leaves_nothing_behind(machine):
    result = install(machine)
    assert result.returncode == 0, result.stderr
    the_new_version_is_installed(machine)


def test_a_cut_in_the_middle_of_the_copy_leaves_the_previous_version(machine):
    # El proceso muere con la copia a medias: no corre ningún «catch» ni «finally».
    override = (
        "function Copy-Item { param($Path, $Destination, [switch]$Recurse, [switch]$Force) "
        "$uno = Get-ChildItem -Path $Path | Where-Object Name -eq 'VideoScriptio.exe'; "
        f"{REAL_CMDLET}Copy-Item -LiteralPath $uno.FullName -Destination $Destination; "
        "[Environment]::Exit(7) }"
    )
    assert install_with(machine, override).returncode == 7
    the_previous_version_is_whole(machine)
    assert install(machine).returncode == 0  # y la corrida siguiente limpia los restos
    the_new_version_is_installed(machine)


def test_a_copy_that_fails_leaves_the_previous_version(machine):
    import msvcrt

    with (machine.payload / "bin" / "ffmpeg.exe").open("r+b") as busy:
        msvcrt.locking(busy.fileno(), msvcrt.LK_NBLCK, 1)
        result = install(machine)
        busy.seek(0)
        msvcrt.locking(busy.fileno(), msvcrt.LK_UNLCK, 1)
    assert result.returncode != 0
    the_previous_version_is_whole(machine)
    assert names(machine.programs) == ["VideoScriptio"]


def test_an_incomplete_copy_leaves_the_previous_version(machine):
    override = (
        "function Copy-Item { param($Path, $Destination, [switch]$Recurse, [switch]$Force) "
        f"{REAL_CMDLET}Copy-Item -Path $Path -Destination $Destination -Recurse -Force; "
        "Remove-Item -LiteralPath (Join-Path $Destination 'bin\\ffmpeg.exe') }"
    )
    result = install_with(machine, override)
    assert result.returncode != 0
    the_previous_version_is_whole(machine)
    assert names(machine.programs) == ["VideoScriptio"]


def failing_rename(of: str, how: str) -> str:
    return (
        "function Rename-Item { param($LiteralPath, $NewName) "
        f"if ($LiteralPath.EndsWith('{of}')) {{ {how} }} "
        f"{REAL_CMDLET}Rename-Item -LiteralPath $LiteralPath -NewName $NewName }}"
    )


def test_if_the_new_copy_cannot_take_its_place_the_previous_one_comes_back(machine):
    result = install_with(machine, failing_rename(".nuevo", "throw 'no se pudo renombrar'"))
    assert result.returncode != 0
    the_previous_version_is_whole(machine)
    assert names(machine.programs) == ["VideoScriptio"]


def test_a_cut_between_the_two_renames_is_repaired_by_the_next_run(machine):
    result = install_with(machine, failing_rename(".nuevo", "[Environment]::Exit(7)"))
    assert result.returncode == 7
    assert not machine.installed.exists()  # la única ventana en que no hay programa
    build.copy_text(build.INSTALLER, machine.payload / "instalar.ps1")
    override = failing_rename(".nuevo", "throw 'tampoco ahora'")
    assert install_with(machine, override).returncode != 0
    the_previous_version_is_whole(machine)


def test_with_the_program_open_nothing_changes_and_it_says_why(machine):
    with (machine.installed / "_internal" / "lib.dll").open("rb"):
        result = install(machine)
    assert result.returncode != 0
    # PowerShell parte sus mensajes de error en líneas.
    assert "abierto" in result.stderr.replace("\r", "").replace("\n", "")
    the_previous_version_is_whole(machine)
    assert names(machine.programs) == ["VideoScriptio"]


@pytest.mark.parametrize("kind", ["carpeta ajena", "enlace"])
def test_a_folder_that_is_not_a_leftover_of_its_own_is_left_alone(machine, tmp_path, kind):
    import _winapi

    elsewhere = tmp_path / "de otra cosa"
    elsewhere.mkdir()
    (elsewhere / "tesoro.txt").write_text("no borrar", "utf-8")
    staging = machine.programs / "VideoScriptio.nuevo"
    if kind == "enlace":
        _winapi.CreateJunction(str(elsewhere), str(staging))
    else:
        elsewhere.rename(staging)
        elsewhere = staging
    result = install(machine)
    assert result.returncode != 0
    assert (elsewhere / "tesoro.txt").read_text("utf-8") == "no borrar"
    the_previous_version_is_whole(machine)


def test_an_update_keeps_the_uninstaller_that_windows_knows_about(machine):
    for name in ("unins000.exe", "unins000.dat"):
        (machine.installed / name).write_bytes(b"desinstalador")
    result = install(machine)
    assert result.returncode == 0, result.stderr
    assert (machine.installed / "unins000.exe").read_bytes() == b"desinstalador"
    assert (machine.installed / "unins000.dat").is_file()


def cut_installer_leftovers(folder) -> None:
    """Lo que deja el instalador si se corta: su programa de desinstalar y el registro vacío."""
    (folder / "unins000.exe").write_bytes(b"desinstalador")
    (folder / "unins000.dat").write_bytes(b"")


def test_an_update_does_not_carry_over_what_a_cut_installer_left(machine):
    cut_installer_leftovers(machine.installed)
    for name in ("unins001.exe", "unins001.dat"):
        (machine.installed / name).write_bytes(b"el vigente")
    result = install(machine)
    assert result.returncode == 0, result.stderr
    assert sorted(path.name for path in machine.installed.glob("unins*")) == [
        "unins001.dat",
        "unins001.exe",
    ]


def test_what_a_cut_installer_left_does_not_block_removing(machine):
    cut_installer_leftovers(machine.installed)
    result = install(machine, remove=True)
    assert result.returncode == 0, result.stderr
    assert not machine.installed.exists()


def test_removing_does_not_orphan_an_installation_made_with_the_installer(machine):
    (machine.installed / "unins000.exe").write_bytes(b"desinstalador")
    machine.before = build.file_digests(machine.installed)
    result = install(machine, remove=True)
    assert result.returncode != 0
    assert "Aplicaciones" in result.stderr.replace("\r", "").replace("\n", "")
    the_previous_version_is_whole(machine)
