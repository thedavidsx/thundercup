"""El paquete de Windows: receta, instalador por usuario, guía y herramientas de construcción."""

from __future__ import annotations

import importlib.util
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).parents[2]
TOOLS = ROOT / "tools"
windows_only = pytest.mark.skipif(sys.platform != "win32", reason="el paquete es de Windows")


def load_tool(name: str):
    spec = importlib.util.spec_from_file_location(f"tool_{name}", TOOLS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- Auditoría ---------------------------------------------------------------------------------


def test_the_audit_ignores_only_findings_that_have_a_written_reason_and_an_expiry_date():
    audit = load_tool("audit")
    assert audit.ACCEPTED
    for identifier, finding in audit.ACCEPTED.items():
        assert identifier.startswith("CVE-") or identifier.startswith("GHSA-")
        assert len(finding.reason) > 40
        assert isinstance(finding.expires, date)


def ignored_by(command: list[str]) -> set[str]:
    return {part.split("=", 1)[1] for part in command if part.startswith("--ignore-vuln=")}


def test_the_audit_command_checks_hashes_and_ignores_exactly_the_accepted_findings():
    audit = load_tool("audit")
    first_day = min(finding.expires for finding in audit.ACCEPTED.values())
    command = audit.command(Path("requirements.txt"), first_day)
    assert "--require-hashes" in command
    assert ignored_by(command) == set(audit.ACCEPTED)


def test_an_accepted_finding_is_good_through_its_date_and_not_after():
    audit = load_tool("audit")
    audit.ACCEPTED = {"CVE-0000-0001": audit.Accepted("x" * 50, date(2027, 1, 15))}
    assert audit.expired(date(2027, 1, 15)) == []
    assert audit.expired(date(2027, 1, 16)) == ["CVE-0000-0001"]
    assert ignored_by(audit.command(Path("r.txt"), date(2027, 1, 15))) == {"CVE-0000-0001"}
    assert ignored_by(audit.command(Path("r.txt"), date(2027, 1, 16))) == set()


@pytest.mark.parametrize(("expires", "code"), [(date(2000, 1, 1), 1), (date(9999, 1, 1), 0)])
def test_an_expired_exception_makes_the_audit_fail_even_if_nothing_else_is_found(
    monkeypatch, capsys, expires, code
):
    audit = load_tool("audit")
    audit.ACCEPTED = {"CVE-0000-0001": audit.Accepted("x" * 50, expires)}
    monkeypatch.setattr(audit, "export_requirements", lambda destination: None)
    # pip-audit sale bien: el paquete ya no está afectado, pero la excepción sigue escrita.
    monkeypatch.setattr(audit.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0))
    assert audit.main() == code
    assert ("Vencida" in capsys.readouterr().out) is bool(code)


def test_a_finding_of_pip_audit_still_fails_the_audit(monkeypatch):
    audit = load_tool("audit")
    audit.ACCEPTED = {}
    monkeypatch.setattr(audit, "export_requirements", lambda destination: None)
    monkeypatch.setattr(audit.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1))
    assert audit.main() == 1


def test_the_full_check_runs_the_shared_audit():
    source = (TOOLS / "check.py").read_text("utf-8")
    assert "audit.py" in source
    assert "pip_audit" not in source  # una sola definición de la auditoría


# --- Receta ------------------------------------------------------------------------------------


def test_the_recipe_builds_the_two_executables_the_settings_expect():
    recipe = (ROOT / "packaging" / "videoscriptio.spec").read_text("utf-8")
    assert 'name="VideoScriptio"' in recipe
    assert 'name="videoscriptio-voz"' in recipe  # el nombre que espera bootstrap/settings.py
    assert "VideoScriptio.ico" in recipe
    settings = (ROOT / "src" / "videoscriptio" / "bootstrap" / "settings.py").read_text("utf-8")
    assert "videoscriptio-voz" in settings


def test_the_recipe_does_not_ship_ffmpeg_models_or_user_material():
    recipe = (ROOT / "packaging" / "videoscriptio.spec").read_text("utf-8").lower()
    assert "ffmpeg" not in recipe.replace("# ffmpeg y ffprobe no se incluyen", "")
    assert "model.bin" not in recipe


def test_the_build_tool_knows_where_everything_goes():
    build = load_tool("build")
    assert build.APP.name == "VideoScriptio" and build.zip_path().suffix == ".zip"
    assert "bin/ffmpeg.exe" in build.EXPECTED_FILES and "bin/ffprobe.exe" in build.EXPECTED_FILES
    assert build.GUIDE.is_file() and build.INVENTORY.is_file() and build.INSTALLER.is_file()


def test_a_chocolatey_launcher_resolves_to_the_real_program(tmp_path):
    build = load_tool("build")
    real = tmp_path / "lib" / "ffmpeg.exe"
    launcher = tmp_path / "bin" / "ffmpeg.exe"
    launcher.parent.mkdir()
    launcher.write_bytes(b"lanzador")
    launcher.with_suffix(".shim").write_text(f'path = "{real}"\n', "utf-8")
    assert build.resolve_launcher(launcher) == real
    assert build.resolve_launcher(tmp_path / "otro.exe") == tmp_path / "otro.exe"


def test_texts_travel_with_a_mark_and_windows_line_endings(tmp_path):
    build = load_tool("build")
    source, target = tmp_path / "a.md", tmp_path / "b.txt"
    source.write_text("año\nñandú\n", "utf-8")
    build.copy_text(source, target)
    data = target.read_bytes()
    assert data.startswith(b"\xef\xbb\xbf") and b"\r\n" in data
    assert data.decode("utf-8-sig") == "año\r\nñandú\r\n"


def test_a_previous_package_that_escapes_its_folder_is_refused(tmp_path):
    import zipfile

    build = load_tool("build")
    archive = tmp_path / "anterior.zip"
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("VideoScriptio-0/VideoScriptio.exe", b"x")
        zipped.writestr("../fuera.txt", b"no debe salir")
    with pytest.raises(ValueError):
        build.extract_package(archive, tmp_path / "destino")
    assert not (tmp_path / "fuera.txt").exists()


def test_a_previous_package_is_extracted_to_its_own_folder(tmp_path):
    import zipfile

    build = load_tool("build")
    archive = tmp_path / "anterior.zip"
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("VideoScriptio-0.1.0/VideoScriptio.exe", b"x")
    top = build.extract_package(archive, tmp_path / "destino")
    assert top.name == "VideoScriptio-0.1.0"
    assert (top / "VideoScriptio.exe").read_bytes() == b"x"


def test_the_archive_description_has_its_exact_size_and_sha256(tmp_path):
    import hashlib

    build = load_tool("build")
    archive = tmp_path / "VideoScriptio-9-win64.zip"
    archive.write_bytes(b"contenido" * 500_000)  # más de un bloque de lectura
    line = build.describe_archive(archive)
    assert f"{archive.stat().st_size} bytes" in line
    assert hashlib.sha256(archive.read_bytes()).hexdigest() in line


def test_the_upgrade_check_tells_a_changed_or_lost_file_from_a_new_one(tmp_path):
    build = load_tool("build")
    (tmp_path / "modelos").mkdir()
    (tmp_path / "modelos" / "m.bin").write_bytes(b"modelo")
    (tmp_path / "preferencias.json").write_text("{}", "utf-8")
    before = build.file_digests(tmp_path)
    (tmp_path / "registro").mkdir()
    (tmp_path / "registro" / "videoscriptio.log").write_text("nuevo", "utf-8")
    assert build.intact(tmp_path, before)  # un archivo nuevo no cuenta
    (tmp_path / "preferencias.json").write_text('{"x": "y"}', "utf-8")
    assert not build.intact(tmp_path, before)  # uno cambiado, sí
    (tmp_path / "preferencias.json").write_text("{}", "utf-8")
    (tmp_path / "modelos" / "m.bin").unlink()
    assert not build.intact(tmp_path, before)  # uno perdido, también


def test_the_smoke_test_environment_has_no_python_and_keeps_user_data_apart(tmp_path):
    build = load_tool("build")
    if sys.platform != "win32":
        pytest.skip("usa variables de Windows")
    environment = build.clean_environment(tmp_path)
    assert environment["PATH"].lower().endswith("system32")
    assert environment["LOCALAPPDATA"].startswith(str(tmp_path))
    assert not any(key.startswith("PYTHON") or key == "VIRTUAL_ENV" for key in environment)


# --- Instalador por usuario --------------------------------------------------------------------


def program_folder(folder: Path, program: str, voice: str) -> Path:
    """Una carpeta con la forma del programa instalado, sin los binarios de verdad."""
    (folder / "_internal").mkdir(parents=True)
    (folder / "_internal" / "lib.dll").write_bytes(b"x")
    (folder / "bin").mkdir()
    (folder / "bin" / "ffmpeg.exe").write_bytes(b"x")
    for name in (program, voice):
        (folder / f"{name}.exe").write_bytes(b"x")
    return folder


@pytest.fixture
def payload(tmp_path):
    """El paquete descomprimido, con su instalador."""
    build = load_tool("build")
    folder = tmp_path / "ZIP" / "VideoScriptio-0"
    program_folder(folder, "VideoScriptio", "videoscriptio-voz")
    build.copy_text(build.INSTALLER, folder / "instalar.ps1")
    return folder


def install(build, payload, where, *, remove=False, script=None):
    return build.run_installer(
        script or payload / "instalar.ps1", where / "Programs" / "VideoScriptio",
        where / "Escritorio", where / "Menu", remove=remove,
    )  # fmt: skip


@windows_only
def test_the_installer_copies_for_the_user_and_creates_both_shortcuts(payload, tmp_path):
    build = load_tool("build")
    result = install(build, payload, tmp_path)
    assert result.returncode == 0, result.stderr
    target = tmp_path / "Programs" / "VideoScriptio"
    assert (target / "VideoScriptio.exe").is_file() and (target / "bin" / "ffmpeg.exe").is_file()
    for folder in ("Escritorio", "Menu"):
        link = tmp_path / folder / "VideoScriptio.lnk"
        assert build.shortcut_target(link) == str(target / "VideoScriptio.exe")


@windows_only
def test_reinstalling_replaces_the_program_and_removing_keeps_the_person_data(payload, tmp_path):
    build = load_tool("build")
    data = tmp_path / "Local" / "VideoScriptio" / "modelos" / "mio.bin"
    document = tmp_path / "Documentos" / "VideoScriptio" / "salida.pdf"
    for kept in (data, document):
        kept.parent.mkdir(parents=True)
        kept.write_text("de la persona", "utf-8")
    assert install(build, payload, tmp_path).returncode == 0
    stale = tmp_path / "Programs" / "VideoScriptio" / "viejo.txt"
    stale.write_text("de una versión anterior", "utf-8")
    assert install(build, payload, tmp_path).returncode == 0
    assert not stale.exists()
    removal = install(build, payload, tmp_path, remove=True)
    assert removal.returncode == 0, removal.stderr
    assert not (tmp_path / "Programs" / "VideoScriptio").exists()
    assert not list(tmp_path.glob("Escritorio/*.lnk")) and not list(tmp_path.glob("Menu/*.lnk"))
    assert data.read_text("utf-8") == document.read_text("utf-8") == "de la persona"


@windows_only
def test_the_installer_refuses_to_delete_or_overwrite_a_folder_that_is_not_its_own(
    payload, tmp_path
):
    build = load_tool("build")
    stranger = tmp_path / "Programs" / "VideoScriptio"
    stranger.mkdir(parents=True)
    (stranger / "tesoro.txt").write_text("de otra cosa", "utf-8")
    for remove in (False, True):
        result = install(build, payload, tmp_path, remove=remove)
        assert result.returncode != 0
        assert (stranger / "tesoro.txt").read_text("utf-8") == "de otra cosa"


@windows_only
def test_the_installer_refuses_to_run_outside_an_unpacked_package(payload, tmp_path):
    build = load_tool("build")
    lonely = tmp_path / "suelto"
    lonely.mkdir()
    build.copy_text(build.INSTALLER, lonely / "instalar.ps1")
    result = install(build, payload, tmp_path, script=lonely / "instalar.ps1")
    assert result.returncode != 0
    assert not (tmp_path / "Programs").exists()


# --- Guía --------------------------------------------------------------------------------------


def test_the_guide_names_the_real_screens_buttons_and_options():
    from videoscriptio.presentation.components.header import STAGES
    from videoscriptio.presentation.themes.catalog import CHOICES
    from videoscriptio.presentation.viewmodels.configure import LANGUAGES, METHODS
    from videoscriptio.presentation.viewmodels.export import FORMAT_ROWS

    guide = (ROOT / "docs" / "guia_de_uso.md").read_text("utf-8")
    names = [
        *STAGES, *(name for name, _ in LANGUAGES), *(name for name, _ in METHODS),
        *(name for _, name, _ in FORMAT_ROWS),
        "Elegir video", "Descargar", "Usar este", "Usar uno de mi equipo", "Procesar video",
        "Copiar para una IA", "Nombres y palabras del video",
        "Capturar", "Exportar", "Abrir carpeta", "Nuevo video", "Cambiar carpeta",
        "Elegir carpeta", "Reintentar", "Cancelar", "Mostrar tiempos en los documentos",
        "Agrupar los archivos en un ZIP", "Evitar imágenes repetidas", "Transcripción de audio",
        "Capturas de pantalla", "instalar.ps1", "-Quitar", "Tema", "Ctrl+K",
        "Si venías de", "Cuánto tarda", "Puntuación",
        *(name for _, name in CHOICES),
    ]  # fmt: skip
    assert [name for name in names if name not in guide] == []


def test_the_guide_promises_nothing_the_product_does_not_do():
    guide = (ROOT / "docs" / "guia_de_uso.md").read_text("utf-8").lower()
    for forbidden in ("telemetría activada", "nube", "suscripción", "actualiza automáticamente"):
        assert forbidden not in guide
