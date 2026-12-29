from dataclasses import replace
from itertools import pairwise

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QPlainTextEdit, QStyleOptionViewItem

from videoscriptio.application.ports.transcription import InstalledModel
from videoscriptio.application.synchronization.process_video import ProcessVideo
from videoscriptio.bootstrap.composition import build_use_cases, build_window
from videoscriptio.domain.options import CaptureMethod
from videoscriptio.domain.segments import RawSegment
from videoscriptio.presentation.components.gallery import CaptureDelegate

pytestmark = pytest.mark.media
LINES = [
    RawSegment(0, 9000, "Primera escena"),
    RawSegment(10_000, 14_000, "Segunda escena con más texto"),
    RawSegment(20_000, 28_000, "Tercera"),
]


class Silent:
    def record(self, *_args, **_kwargs):
        return None


class ScriptedVoice:
    """Doble del motor: entrega un guion fijo."""

    def execute(self, media, options, workspace, sink, cancellation, collect):
        for line in LINES:
            collect(line)
        return "es"


@pytest.fixture
def window(qtbot, settings, scenes_video):
    use_cases = build_use_cases(settings)
    process = ProcessVideo(use_cases.process_video._extract_captures, ScriptedVoice(), Silent())
    window = build_window(replace(use_cases, process_video=process), settings)
    window.configure.model._installed = InstalledModel("doble", "/m")
    window.ask = lambda *_: True
    qtbot.addWidget(window)
    window.show()
    window.session.open(str(scenes_video))
    qtbot.waitUntil(lambda: window.session.media is not None, timeout=10_000)
    yield window
    window.close()


def process(window, qtbot, **options):
    options = {"method": CaptureMethod.INTERVAL, "interval_ms": 5000} | options
    window.configure.update(**options)
    window.configure_page.start.click()
    qtbot.waitUntil(lambda: window.stages.currentIndex() == 2, timeout=30_000)
    return window.review_page


def seek(window, qtbot, position):
    window.player.seek(position)
    qtbot.waitUntil(lambda: window.review.position_ms == position, timeout=5000)


def click(view, qtbot, row, where=None):
    rect = view.visualRect(view.model().index(row))
    point = where(rect) if where else rect.center()
    qtbot.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)


def checkbox(rect):
    return CaptureDelegate.check_box(rect).center().toPoint()


def test_text_images_and_player_move_together(window, qtbot):
    page = process(window, qtbot)
    click(page.gallery, qtbot, 2)
    qtbot.waitUntil(lambda: window.player.position_ms == 10_000, timeout=5000)
    assert window.review.active_segment == "s000002"
    click(page.transcript, qtbot, 2)
    qtbot.waitUntil(lambda: window.player.position_ms == 20_000, timeout=5000)
    assert window.review.current_capture == "c000020000"
    seek(window, qtbot, 15_000)  # pausa entre frases
    assert window.review.active_segment is None
    assert window.review.current_capture == "c000015000"


def test_the_checkbox_does_not_move_the_player(window, qtbot):
    page = process(window, qtbot)
    seek(window, qtbot, 12_000)
    click(page.gallery, qtbot, 4, checkbox)
    assert not window.review.review.captures[4].included
    assert page.counter.text() == "5 de 6 seleccionadas"
    assert window.player.position_ms == 12_000
    click(page.gallery, qtbot, 4, checkbox)
    assert window.review.all_included
    page.gallery.setCurrentIndex(page.gallery.model().index(1))
    qtbot.keyClick(page.gallery, Qt.Key.Key_Space)
    assert not window.review.review.captures[1].included
    page.select_all.click()
    assert window.review.all_included


def test_capture_the_current_instant(window, qtbot):
    page = process(window, qtbot)
    seek(window, qtbot, 12_345)
    page.capture.click()
    qtbot.waitUntil(lambda: len(window.review.review.captures) == 7, timeout=10_000)
    times = [c.time_ms for c in window.review.review.captures]
    assert times == sorted(times)
    assert 12_333 in times
    assert window.session.has_unsaved_changes


def test_correct_a_sentence(window, qtbot):
    page = process(window, qtbot)
    page.edit.click()
    click(page.transcript, qtbot, 1)
    editor = page.transcript.findChild(QPlainTextEdit)
    editor.setPlainText("Segunda escena corregida")
    qtbot.keyClick(editor, Qt.Key.Key_Space)
    assert not window.player.playing  # el espacio es del editor
    qtbot.keyClick(editor, Qt.Key.Key_Return)
    segment = window.review.review.segments[1]
    assert "corregida" in segment.text
    assert segment.original_text == "Segunda escena con más texto"
    page.edit.click()
    click(page.transcript, qtbot, 1)
    qtbot.waitUntil(lambda: window.player.position_ms == 10_000, timeout=5000)


def test_search_and_shortcuts(window, qtbot):
    page = process(window, qtbot)
    window.activateWindow()
    page.setFocus()
    qtbot.keyClick(page, Qt.Key.Key_Right)
    qtbot.waitUntil(lambda: window.player.position_ms == 5000, timeout=5000)
    qtbot.keyClick(page, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
    qtbot.keyClicks(page.search, "TERCERA")
    assert page.transcript.model().rowCount() == 1
    qtbot.keyClicks(page.search, "x")
    assert page.empty.text() == "Sin coincidencias."
    page.search.clear()
    assert page.transcript.model().rowCount() == 3


def test_scrolling_suspends_following(window, qtbot):
    page = process(window, qtbot)
    assert not page.follow.isVisible()
    page.transcript.scrolled_by_user.emit()
    assert page.follow.isVisible()
    page.follow.click()
    assert not page.follow.isVisible()


@pytest.mark.parametrize(
    ("options", "text", "images"),
    [({"captures": False}, True, False), ({"transcribe": False}, False, True), ({}, True, True)],
)
def test_the_three_outputs(window, qtbot, options, text, images):
    page = process(window, qtbot, **options)
    assert page.text_panel.isVisible() is text
    assert page.gallery_panel.isVisible() is images
    assert page.capture.isVisible() is images


def test_manual_mode_opens_the_review_empty(window, qtbot):
    page = process(window, qtbot, transcribe=False, method=CaptureMethod.MANUAL)
    assert page.gallery.model().rowCount() == 0
    assert "Usa Capturar" in page.no_captures.text()
    page.capture.click()
    qtbot.waitUntil(lambda: page.gallery.model().rowCount() == 1, timeout=10_000)


def test_reprocessing_needs_confirmation(window, qtbot):
    page = process(window, qtbot)
    window.review.edit("s000001", "cambio")
    page.configure.click()
    window.ask = lambda *_: False
    window.configure_page.start.click()
    assert window.review.review.segments[0].text == "cambio"
    window.show_stage(2)
    assert window.stages.currentIndex() == 2


def test_late_events_do_not_touch_a_new_job(window, qtbot):
    page = process(window, qtbot)
    seek(window, qtbot, 7777)
    page.capture.click()
    window.processing.discarded.emit()  # antes de que llegue la captura se descarta el trabajo
    window.review.load()  # y termina otro
    qtbot.waitUntil(lambda: not window.review.capturing, timeout=10_000)
    assert len(window.review.review.captures) == 6


def test_the_waveform_is_the_real_audio(window, qtbot, make_video, monkeypatch):
    half = make_video(
        "medio.mp4", "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=10:duration=10",
        "-f", "lavfi", "-i", "sine=frequency=300:duration=5", "-c:v", "libx264", "-c:a", "aac",
    )  # fmt: skip
    window.session.open(str(half), confirmed=True)
    qtbot.waitUntil(lambda: window.session.media.name == "medio.mp4", timeout=10_000)
    qtbot.waitUntil(lambda: bool(window.review.waveform), timeout=10_000)
    peaks = window.review.waveform
    assert min(peaks[5:60]) > 0.8
    assert max(peaks[72:]) < 0.05


@pytest.mark.parametrize("size", [(1440, 960), (1366, 768), (911, 512), (720, 480)])
def test_everything_fits_the_width(window, qtbot, size):
    page = process(window, qtbot)
    window.resize(*size)
    qtbot.wait(50)
    assert page.widget().minimumSizeHint().width() <= page.viewport().width()
    corners = [w.mapTo(page.widget(), QPoint(w.width(), 0)).x()
               for w in (page.export, page.capture, page.edit, page.select_all)]  # fmt: skip
    assert max(corners) <= page.widget().width()


def test_many_captures_stay_light(window, qtbot):
    """Mil capturas en la lista: se dibujan solo las visibles."""
    page = process(window, qtbot)
    base = window.review.review.captures[0]
    many = tuple(replace(base, id=f"x{n}", time_ms=n) for n in range(1000))
    asked = []
    page.gallery.captures._path = lambda capture: asked.append(capture.id) or ""
    page.gallery.captures.show(many)
    qtbot.wait(100)
    page.gallery.grab()
    assert 0 < len(set(asked)) < 60


def test_rows_adapt_to_the_width(window, qtbot):
    page = process(window, qtbot)
    model, view = page.transcript.model(), page.transcript
    window.resize(720, 700)
    qtbot.wait(100)
    rects = [view.visualRect(model.index(row)) for row in range(3)]
    for row, rect in enumerate(rects):
        needed = view.itemDelegate().sizeHint(option(view, rect), model.index(row)).height()
        assert rect.height() >= needed
    assert all(a.bottom() < b.top() for a, b in pairwise(rects))


def option(view, rect):
    result = QStyleOptionViewItem()
    result.widget, result.rect, result.font = view, rect, view.font()
    return result


def test_finishing_the_edition_keeps_what_was_written(window, qtbot):
    page = process(window, qtbot)
    page.edit.click()
    click(page.transcript, qtbot, 0)
    page.transcript.findChild(QPlainTextEdit).setPlainText("Guardado al salir")
    page.edit.click()
    assert window.review.review.segments[0].text == "Guardado al salir"
    assert not page.transcript.editing
