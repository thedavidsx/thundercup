import pytest
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QWidget

from videoscriptio.application.ports.transcription import InstalledModel
from videoscriptio.bootstrap.composition import build_use_cases, build_window
from videoscriptio.domain.errors import ErrorCode
from videoscriptio.presentation.viewmodels.messages import MESSAGES

pytestmark = pytest.mark.media


@pytest.fixture
def window(qtbot, settings):
    window = build_window(build_use_cases(settings), settings)
    qtbot.addWidget(window)
    window.show()
    return window


def drop(window, *urls):
    data = QMimeData()
    data.setUrls([QUrl(url) if "://" in url else QUrl.fromLocalFile(url) for url in urls])
    copy, left, none = (
        Qt.DropAction.CopyAction, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
    )  # fmt: skip
    window.import_page.zone.dropEvent(QDropEvent(QPointF(5, 5), copy, data, left, none))


def opened(window, qtbot, video):
    drop(window, str(video))
    qtbot.waitUntil(
        lambda: window.session.media is not None and not window.session.busy, timeout=10_000
    )


def test_drop_opens_and_previews_only_after_validation(window, qtbot, scenes_video):
    assert window.player.media is None
    opened(window, qtbot, scenes_video)
    assert window.stages.currentIndex() == 1
    assert window.configure_page.summary.text().startswith("00:30")
    qtbot.waitUntil(lambda: window.configure_page.surface._frame.isValid(), timeout=10_000)


@pytest.mark.parametrize(
    ("urls", "expected"),
    [
        (["https://ejemplo.invalid/v.mp4"], "No se admiten direcciones"),
        (["file://servidor/carpeta/v.mp4"], "No se admiten direcciones"),
        (["/a.mp4", "/b.mp4"], "un solo archivo"),
    ],
)
def test_bad_drops_are_explained_and_never_reach_the_player(window, qtbot, urls, expected):
    drop(window, *urls)
    qtbot.waitUntil(lambda: window.import_page.error.isVisible(), timeout=5000)
    assert expected in window.import_page.error.text()
    assert window.stages.currentIndex() == 0
    assert window.player.media is None


def test_replacing_a_video_with_changes(window, qtbot, scenes_video, make_video, monkeypatch):
    silent = make_video("mudo.mp4", "-f", "lavfi", "-i", "testsrc2=size=160x120:duration=2")
    opened(window, qtbot, scenes_video)
    window.session.mark_changed()
    answers = iter([False, True])
    monkeypatch.setattr(window, "ask", lambda *_: next(answers))
    window.session.open(str(silent))
    assert window.session.media.name == scenes_video.name  # dijo que no
    window.session.open(str(silent))
    qtbot.waitUntil(lambda: window.session.media.name == "mudo.mp4", timeout=10_000)
    assert not window.configure_page.transcribe.isEnabled()
    assert window.player.media.name == "mudo.mp4"


def test_a_failed_replacement_keeps_the_open_video(window, qtbot, scenes_video, tmp_path):
    opened(window, qtbot, scenes_video)
    fake = tmp_path / "falso.mp4"
    fake.write_text("hola")
    window.show_stage(0)
    window.session.open(str(fake))
    qtbot.waitUntil(lambda: bool(window.session.error), timeout=5000)
    assert window.session.media.name == scenes_video.name


def test_play_seek_and_keyboard(window, qtbot, scenes_video):
    opened(window, qtbot, scenes_video)
    surface, player = window.configure_page.surface, window.player
    qtbot.waitUntil(lambda: surface._frame.isValid(), timeout=10_000)
    qtbot.keyClick(surface, Qt.Key.Key_Right)
    qtbot.waitUntil(lambda: player.position_ms == 5000, timeout=5000)
    qtbot.keyClick(surface, Qt.Key.Key_Space)
    qtbot.waitUntil(lambda: player.playing and player.position_ms > 5200, timeout=8000)
    qtbot.keyClick(surface, Qt.Key.Key_Space)
    assert not player.playing
    player.seek(99_000_000)
    qtbot.waitUntil(lambda: player.position_ms == player.media.duration_ms - 1, timeout=5000)


def test_the_page_reacts_to_the_options(window, qtbot, scenes_video):
    opened(window, qtbot, scenes_video)
    page = window.configure_page
    assert "Instala el modelo" in page.note.text()
    assert [row.action for row in window.configure.model.rows] == ["download", "download"]
    assert page.findChild(QWidget, "model-precise").isVisibleTo(page)
    assert page.findChild(QWidget, "model-small").isVisibleTo(page)
    window.configure.model._installed = InstalledModel("mini", "/m")
    page.captures.click()
    assert not page.method_row.isVisibleTo(page)
    assert page.note.text() == "Solo se generará el texto."
    page.transcribe.click()
    assert not page.start.isEnabled()


@pytest.mark.parametrize("size", [(1366, 768), (911, 512), (1920, 1080), (720, 480)])
def test_nothing_is_cut_horizontally(window, qtbot, scenes_video, size):
    opened(window, qtbot, scenes_video)
    window.resize(*size)
    qtbot.wait(50)
    page = window.configure_page
    assert page.widget().minimumSizeHint().width() <= page.viewport().width()


def test_every_error_has_a_message():
    assert set(MESSAGES) == set(ErrorCode)
