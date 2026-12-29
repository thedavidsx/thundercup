"""El cambio de nombre: la carpeta de datos de ThunderCup pasa a VideoScriptio una sola vez."""

from __future__ import annotations

import json
import logging
import os
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.unit.test_packaging import load_tool
from videoscriptio.bootstrap import main as startup
from videoscriptio.bootstrap.settings import load_settings
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.infrastructure.filesystem.migration import (
    legacy_data_folder,
    migrate_data_folder,
)
from videoscriptio.infrastructure.transcription.models import SMALL
from videoscriptio.presentation.themes.active import current
from videoscriptio.presentation.themes.catalog import DARK, LIGHT
from videoscriptio.presentation.themes.palette import apply_theme
from videoscriptio.presentation.viewmodels.messages import message

NEW_NAME = "VideoScriptio" if sys.platform == "win32" else "videoscriptio"
digests = load_tool("build").file_digests


def folders(tmp_path: Path) -> tuple[Path, Path]:
    current_folder = tmp_path / "Local" / NEW_NAME
    current_folder.parent.mkdir()
    return legacy_data_folder(current_folder), current_folder


def old_data(folder: Path, output: Path) -> None:
    """Lo que deja la 0.2.0: preferencias, un modelo descargado por el programa y el registro."""
    output.mkdir(parents=True)
    preferences = {
        "theme": "dark",
        "output_dir": str(output),
        "speech_model_choice": SMALL.key,
        "speech_model_folder": str(output.parent / "ThunderCup" / "mi modelo"),
    }
    model = folder / "modelos" / f"faster-whisper-small-{SMALL.revision[:8]}"
    model.mkdir(parents=True)
    (model / "config.json").write_text("{}", "utf-8")
    (model / "vocabulary.txt").write_text("hola", "utf-8")
    (model / "tokenizer.json").write_text("{}", "utf-8")
    (model / "model.bin").write_bytes(b"m" * 4096)
    (folder / "preferencias.json").write_text(json.dumps(preferences), "utf-8")
    (folder / "registro").mkdir()
    (folder / "registro" / "thundercup.log").write_text("de antes\n", "utf-8")


def failure_code(current_folder: Path) -> ErrorCode:
    with pytest.raises(VideoScriptioError) as caught:
        migrate_data_folder(current_folder)
    return caught.value.code


def test_the_new_names_are_the_ones_the_program_uses():
    settings = load_settings()
    assert settings.data_dir.name == NEW_NAME
    assert settings.output_dir.name == "VideoScriptio"
    assert legacy_data_folder(settings.data_dir).parent == settings.data_dir.parent


def test_the_old_folder_is_renamed_with_everything_inside(tmp_path):
    legacy, new = folders(tmp_path)
    old_data(legacy, tmp_path / "Documentos" / "ThunderCup")
    before = digests(legacy)
    migrate_data_folder(new)
    assert not os.path.lexists(legacy)
    assert digests(new) == before  # las rutas que eligió la persona siguen escritas igual
    migrate_data_folder(new)  # abrir otra vez no hace nada
    assert digests(new) == before


def test_without_old_data_nothing_is_created(tmp_path):
    legacy, new = folders(tmp_path)
    migrate_data_folder(new)
    assert not os.path.lexists(new) and not os.path.lexists(legacy)


def test_with_both_folders_the_new_one_is_used_and_the_old_one_stays(tmp_path):
    legacy, new = folders(tmp_path)
    old_data(legacy, tmp_path / "Documentos" / "ThunderCup")
    new.mkdir()
    (new / "preferencias.json").write_text('{"theme": "light"}', "utf-8")
    before = digests(legacy), digests(new)
    migrate_data_folder(new)
    assert (digests(legacy), digests(new)) == before


def test_a_refused_rename_stops_and_changes_nothing(tmp_path, monkeypatch):
    legacy, new = folders(tmp_path)
    old_data(legacy, tmp_path / "Documentos" / "ThunderCup")
    before = digests(legacy)

    def refuse(_self, _target):
        raise PermissionError("en uso")

    monkeypatch.setattr(Path, "rename", refuse)
    assert failure_code(new) is ErrorCode.DATA_FOLDER_BLOCKED
    assert digests(legacy) == before and not os.path.lexists(new)


@pytest.mark.skipif(
    sys.platform != "win32", reason="solo Windows impide renombrar con algo abierto"
)
def test_the_old_program_still_open_blocks_the_move_until_it_is_closed(tmp_path):
    legacy, new = folders(tmp_path)
    old_data(legacy, tmp_path / "Documentos" / "ThunderCup")
    before = digests(legacy)
    with (legacy / "registro" / "thundercup.log").open("a", encoding="utf-8"):
        assert failure_code(new) is ErrorCode.DATA_FOLDER_BLOCKED
        assert digests(legacy) == before and not os.path.lexists(new)
    migrate_data_folder(new)
    assert digests(new) == before


def test_another_window_that_moved_it_first_is_not_an_error(tmp_path, monkeypatch):
    legacy, new = folders(tmp_path)
    old_data(legacy, tmp_path / "Documentos" / "ThunderCup")
    rename = Path.rename

    def lose_the_race(self, target):
        rename(self, target)
        raise FileNotFoundError(str(self))

    monkeypatch.setattr(Path, "rename", lose_the_race)
    migrate_data_folder(new)
    assert (new / "preferencias.json").is_file()


def link_to_folder(link: Path, target: Path) -> None:
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))  # una unión no pide permisos
    else:
        link.symlink_to(target, target_is_directory=True)


def test_a_linked_old_folder_is_not_followed(tmp_path):
    legacy, new = folders(tmp_path)
    elsewhere = tmp_path / "en otro lugar"
    old_data(elsewhere, tmp_path / "Documentos" / "ThunderCup")
    before = digests(elsewhere)
    link_to_folder(legacy, elsewhere)
    assert failure_code(new) is ErrorCode.DATA_FOLDER_LINKED
    assert digests(elsewhere) == before
    assert os.path.lexists(legacy) and not os.path.lexists(new)


@pytest.mark.parametrize("occupied", ["old", "new"])
def test_a_file_where_a_folder_belongs_is_left_alone(tmp_path, occupied):
    legacy, new = folders(tmp_path)
    if occupied == "old":
        legacy.write_text("no es una carpeta", "utf-8")
    else:
        old_data(legacy, tmp_path / "Documentos" / "ThunderCup")
        new.write_text("no es una carpeta", "utf-8")
    assert failure_code(new) is ErrorCode.DATA_FOLDER_BLOCKED
    assert os.path.lexists(legacy)


# --- Al abrir el programa --------------------------------------------------------------------


@pytest.fixture
def launch(settings, tmp_path, monkeypatch, qapp):
    """Corre `main()` de verdad, sin bucle de eventos ni ventana en pantalla."""
    isolated = replace(
        settings,
        data_dir=tmp_path / "Local" / NEW_NAME,
        output_dir=tmp_path / "Documentos" / "VideoScriptio",
    )
    seen = SimpleNamespace(settings=isolated, use_cases=None, window=None, warnings=[])
    handlers = []
    build, log_to_file = startup.build_window, startup.log_to_file

    def capture_window(use_cases, given):
        seen.use_cases, seen.window = use_cases, build(use_cases, given)
        seen.window.show_placed = lambda: None
        return seen.window

    monkeypatch.setattr(startup, "load_settings", lambda: isolated)
    monkeypatch.setattr(startup, "set_windows_app_id", lambda: None)
    monkeypatch.setattr(startup, "configure_application", lambda _app: None)
    monkeypatch.setattr(startup, "QApplication", lambda _argv: SimpleNamespace(exec=lambda: 0))
    monkeypatch.setattr(startup, "build_window", capture_window)
    monkeypatch.setattr(startup, "log_to_file", lambda path: handlers.append(log_to_file(path)))
    monkeypatch.setattr(
        startup.QMessageBox, "critical", lambda _parent, *texts: seen.warnings.append(texts)
    )
    isolated.data_dir.parent.mkdir()
    yield seen
    for handler in filter(None, handlers):
        logging.getLogger("videoscriptio").removeHandler(handler)
        handler.close()
    if seen.window is not None:
        seen.window.close()
    apply_theme(qapp, LIGHT)


@pytest.mark.media
def test_opening_the_new_version_keeps_preferences_theme_and_models(launch, tmp_path):
    new = launch.settings.data_dir
    legacy = legacy_data_folder(new)
    output = tmp_path / "Documentos" / "ThunderCup"
    old_data(legacy, output)
    models = digests(legacy / "modelos")

    assert startup.main() == 0

    assert launch.warnings == []
    assert not os.path.lexists(legacy)
    assert current() is DARK
    installed = launch.use_cases.speech_model.installed()
    assert installed is not None and installed.key == SMALL.key  # no hay nada que descargar
    assert Path(installed.folder).parent == new / "modelos"
    assert digests(new / "modelos") == models
    assert launch.window.configure.output_dir == output  # la carpeta elegida no cambia
    assert (new / "registro" / "videoscriptio.log").is_file()


def test_a_blocked_start_warns_and_does_not_start_from_scratch(launch, tmp_path, monkeypatch):
    new = launch.settings.data_dir
    legacy = legacy_data_folder(new)
    old_data(legacy, tmp_path / "Documentos" / "ThunderCup")
    before = digests(legacy)

    def refuse(_self, _target):
        raise PermissionError("en uso")

    monkeypatch.setattr(Path, "rename", refuse)

    assert startup.main() == 1

    assert launch.warnings == [("VideoScriptio", message(ErrorCode.DATA_FOLDER_BLOCKED))]
    assert launch.window is None
    assert digests(legacy) == before and not os.path.lexists(new)
