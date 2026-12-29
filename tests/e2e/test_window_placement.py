"""La ventana real: abre dentro de la pantalla y recuerda dónde quedó."""

from dataclasses import replace

import pytest
from PySide6.QtGui import QGuiApplication

from videoscriptio.bootstrap.composition import build_use_cases, build_window
from videoscriptio.presentation.views.window_placement import FRAME_HEIGHT, Placement

pytestmark = pytest.mark.media


def open_window(qtbot, settings):
    window = build_window(build_use_cases(settings), settings)
    qtbot.addWidget(window)
    window.show_placed()
    return window


def test_the_window_opens_inside_the_available_area_of_the_screen(qtbot, settings, tmp_path):
    isolated = replace(settings, data_dir=tmp_path / "datos")
    window = open_window(qtbot, isolated)
    area = QGuiApplication.primaryScreen().availableGeometry()
    assert window.width() <= area.width() and window.height() <= area.height()
    assert area.intersects(window.geometry())
    window.close()


def test_it_remembers_size_and_position_and_reopens_there(qtbot, settings, tmp_path):
    isolated = replace(settings, data_dir=tmp_path / "datos")
    area = QGuiApplication.primaryScreen().availableGeometry()
    first = open_window(qtbot, isolated)
    if first.isMaximized():
        first.showNormal()
    first.resize(max(area.width() // 2, 720), max(area.height() // 2, 480))
    first.move(area.x() + 20, area.y() + 20)
    first.close()
    saved = Placement.decode(first._memory.recall())
    assert saved is not None and not saved.maximized
    second = open_window(qtbot, isolated)
    assert (second.width(), second.height()) == (saved.width, saved.height)
    assert second.frameGeometry().x() == saved.x
    second.close()


def test_a_damaged_or_hostile_remembered_value_is_ignored(qtbot, settings, tmp_path):
    isolated = replace(settings, data_dir=tmp_path / "datos")
    isolated.data_dir.mkdir()
    (isolated.data_dir / "preferencias.json").write_text('{"window": "x,y,z"}', "utf8")
    window = open_window(qtbot, isolated)
    area = QGuiApplication.primaryScreen().availableGeometry()
    assert area.intersects(window.geometry()) and window.height() <= area.height() + FRAME_HEIGHT
    window.close()
