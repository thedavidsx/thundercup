"""El archivo de preferencias es un dato sin confianza: solo se aceptan carpetas locales válidas."""

from dataclasses import replace

import pytest

from videoscriptio.bootstrap.composition import build_use_cases, build_window
from videoscriptio.infrastructure.filesystem.preferences import JsonPreferences, RememberedFolder


def memory(tmp_path):
    return RememberedFolder(JsonPreferences(tmp_path / "preferencias.json"))


def test_a_chosen_folder_survives_a_restart(tmp_path):
    destination = tmp_path / "capturas"
    destination.mkdir()
    memory(tmp_path).remember(str(destination))
    assert memory(tmp_path).recall() == str(destination)


def test_nothing_is_recalled_before_choosing(tmp_path):
    assert memory(tmp_path).recall() == ""


def test_a_folder_that_no_longer_exists_is_forgotten(tmp_path):
    gone = tmp_path / "borrada"
    gone.mkdir()
    remembered = memory(tmp_path)
    remembered.remember(str(gone))
    gone.rmdir()
    assert remembered.recall() == ""


@pytest.mark.parametrize(
    "value", ["relativa/carpeta", "\\\\servidor\\compartido", "//servidor/compartido", "."]
)
def test_relative_and_network_folders_are_never_recalled(tmp_path, value):
    remembered = memory(tmp_path)
    remembered.remember(value)
    assert remembered.recall() == ""


def test_a_damaged_preferences_file_is_ignored(tmp_path):
    (tmp_path / "preferencias.json").write_text("{no es json", "utf8")
    assert memory(tmp_path).recall() == ""
    remembered = memory(tmp_path)
    remembered.remember(str(tmp_path))
    assert remembered.recall() == str(tmp_path)


@pytest.mark.media
def test_the_window_offers_the_folder_chosen_in_the_previous_session(qtbot, settings, tmp_path):
    isolated = replace(settings, data_dir=tmp_path / "datos")
    destination = tmp_path / "destino"
    destination.mkdir()
    first = build_window(build_use_cases(isolated), isolated)
    qtbot.addWidget(first)
    assert first.configure.output_dir == isolated.output_dir
    first.configure.choose_output(str(destination))
    second = build_window(build_use_cases(isolated), isolated)
    qtbot.addWidget(second)
    assert second.configure.output_dir == destination
