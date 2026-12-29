"""TC-016: «Reintentar» no borra lo que la persona hizo sobre un resultado parcial.

La ventana real y la extracción real, con un motor de voz de guion fijo y cortes a pedido.
"""

from __future__ import annotations

import time
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox, QPlainTextEdit

from videoscriptio.application.exports.document import ExportFormat as F
from videoscriptio.application.ports.transcription import InstalledModel
from videoscriptio.application.synchronization.process_video import ProcessVideo
from videoscriptio.bootstrap.composition import build_use_cases, build_window
from videoscriptio.domain.captures import CaptureOrigin
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.options import CaptureMethod
from videoscriptio.domain.segments import RawSegment
from videoscriptio.presentation.viewmodels.export import ExportState
from videoscriptio.presentation.viewmodels.processing import State

pytestmark = pytest.mark.media

QUESTION = (
    "¿Reintentar la transcripción?",
    "El texto se transcribe de nuevo y se perderán tus correcciones.",
    "Reintentar",
)
ALL = [0, 5000, 10_000, 15_000, 20_000, 25_000]
MANUAL_ID = "c000012000"
FIRST = RawSegment(0, 9000, "Primera escena")
SECOND = RawSegment(10_000, 14_000, "Segunda escena")
THIRD = RawSegment(20_000, 24_000, "Tercera escena")
WAIT = "espera que la persona cancele"


class Silent:
    def record(self, *_args, **_kwargs):
        return None

    def failure(self, *_args, **_kwargs):
        return None


class Captures:
    """La extracción real, cortada después de las capturas que diga cada intento del plan."""

    def __init__(self, real):
        self.real = real
        self.cuts: list[int | None] = []
        self.calls = 0

    def execute(self, media, options, workspace, sink, cancellation, collect):
        self.calls += 1
        cut = self.cuts.pop(0) if self.cuts else None
        taken: list[object] = []

        def limited(capture):
            if len(taken) == cut:
                raise VideoScriptioError(ErrorCode.ENGINE_FAILED)
            taken.append(capture)
            collect(capture)

        self.real.execute(media, options, workspace, sink, cancellation, limited)


class Voice:
    """Cada intento entrega sus frases y termina como diga el plan: bien, con error o esperando."""

    def __init__(self):
        self.attempts: list[tuple[tuple[RawSegment, ...], object]] = []
        self.calls = 0

    def execute(self, media, options, workspace, sink, cancellation, collect):
        self.calls += 1
        lines, end = self.attempts.pop(0) if self.attempts else ((FIRST, SECOND, THIRD), None)
        for line in lines:
            collect(line)
        if end is WAIT:
            while True:
                cancellation.check()
                time.sleep(0.01)
        if isinstance(end, ErrorCode):
            raise VideoScriptioError(end)
        return "es"


BROKEN = ((FIRST, SECOND), ErrorCode.TRANSCRIPTION_FAILED)


class Dialogs:
    """Reemplaza el cuadro de confirmación: anota lo que se preguntó y contesta."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, str, str]] = []
        self.answer = True

    def __call__(self, title: str, detail: str, accept: str) -> bool:
        self.asked.append((title, detail, accept))
        return self.answer


@pytest.fixture
def isolated(settings, tmp_path):
    return replace(settings, data_dir=tmp_path / "datos", output_dir=tmp_path / "salida")


@pytest.fixture
def engines(isolated):
    use_cases = build_use_cases(isolated)
    return use_cases, Captures(use_cases.process_video._extract_captures), Voice()


@pytest.fixture
def window(qtbot, isolated, engines, scenes_video):
    use_cases, captures, voice = engines
    process_video = ProcessVideo(captures, voice, Silent())
    window = build_window(replace(use_cases, process_video=process_video), isolated)
    window.configure.model._installed = InstalledModel("doble", "/m")
    window.ask = Dialogs()
    qtbot.addWidget(window)
    window.show()
    window.session.open(str(scenes_video))
    qtbot.waitUntil(lambda: window.session.media is not None, timeout=10_000)
    yield window
    window.ask = lambda *_: True
    window.close()
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=10_000)


@pytest.fixture
def voice(engines):
    return engines[2]


@pytest.fixture
def extraction(engines):
    return engines[1]


def settle(window, qtbot):
    qtbot.waitUntil(lambda: not window.processing.running, timeout=30_000)


def process(window, qtbot):
    window.configure.update(method=CaptureMethod.INTERVAL, interval_ms=5000, skip_similar=False)
    window.configure_page.start.click()
    settle(window, qtbot)
    assert window.processing.state is State.PARTIAL


def capture_at(window, qtbot, position_ms):
    """Como la persona: se para en ese instante y pulsa Capturar."""
    window.show_stage(2)
    window.review.move_to(position_ms)
    window.review_page.capture.click()
    qtbot.waitUntil(lambda: not window.review.capturing, timeout=10_000)
    assert not window.review.error


def work_on_it(window, qtbot, *, correct=True):
    """Corrige, desmarca la primera captura y agrega una a mano."""
    if correct:
        window.review.edit("s000001", "Primera, corregida")
    window.review.include("c000000000", False)
    capture_at(window, qtbot, 12_000)


def retry(window, qtbot):
    window.show_stage(1)
    assert window.processing_page.isVisible()
    window.processing_page.retry.click()
    settle(window, qtbot)


def shown(window):
    return [(c.id, c.included, c.origin) for c in window.review.review.captures]


def texts(window):
    return [segment.text for segment in window.review.review.segments]


def times(window):
    return [capture.time_ms for capture in window.review.review.captures]


def files_exist(window):
    workspace = window.processing.workspace
    return all(
        Path(workspace.path(name)).is_file()
        for capture in window.review.review.captures
        for name in (capture.file, capture.thumbnail)
    )


def assert_kept(window):
    """La selección y la captura a mano, con su archivo."""
    kept = {c.id: c for c in window.review.review.captures}
    assert len(kept) == len(window.review.review.captures), "captura duplicada"
    assert not kept["c000000000"].included
    assert kept[MANUAL_ID].origin is CaptureOrigin.MANUAL and kept[MANUAL_ID].included
    assert files_exist(window)


def test_failed_captures_keep_the_corrections_the_selection_and_the_manual_ones(
    window, qtbot, extraction, voice
):
    extraction.cuts = [2]
    process(window, qtbot)
    work_on_it(window, qtbot)
    retry(window, qtbot)
    assert window.processing.state is State.DONE
    assert window.ask.asked == []  # el texto no se repite: no hay nada que preguntar
    assert voice.calls == 1
    assert texts(window) == ["Primera, corregida", "Segunda escena", "Tercera escena"]
    assert times(window) == sorted([*ALL, 12_000])
    assert_kept(window)
    # Y se ve: la pantalla muestra la corrección y la galería trae la captura.
    assert window.stages.currentIndex() == 2
    assert window.review_page.transcript.model().index(0).data() == "Primera, corregida"
    assert window.review_page.gallery.captures.rowCount() == 7


def test_failed_transcription_without_corrections_retries_without_asking(
    window, qtbot, extraction, voice
):
    voice.attempts = [BROKEN]
    process(window, qtbot)
    work_on_it(window, qtbot, correct=False)
    retry(window, qtbot)
    assert window.processing.state is State.DONE
    assert window.ask.asked == []
    assert extraction.calls == 1
    assert texts(window) == ["Primera escena", "Segunda escena", "Tercera escena"]
    assert times(window) == sorted([*ALL, 12_000])
    assert_kept(window)


def test_with_corrections_it_asks_first_and_cancelling_changes_nothing(window, qtbot, voice):
    voice.attempts = [BROKEN]
    process(window, qtbot)
    work_on_it(window, qtbot)
    before = (window.processing.result, texts(window), shown(window))
    window.ask.answer = False
    retry(window, qtbot)
    assert window.ask.asked == [QUESTION]
    assert window.processing.state is State.PARTIAL and voice.calls == 1
    assert (window.processing.result, texts(window), shown(window)) == before

    window.ask.answer = True
    retry(window, qtbot)
    assert window.ask.asked == [QUESTION, QUESTION]
    assert window.processing.state is State.DONE and voice.calls == 2
    assert texts(window) == ["Primera escena", "Segunda escena", "Tercera escena"]
    assert not window.review.review.corrected
    assert_kept(window)


def test_both_tasks_failed_keep_what_the_person_did(window, qtbot, extraction, voice):
    extraction.cuts = [3]
    voice.attempts = [BROKEN]
    process(window, qtbot)
    work_on_it(window, qtbot)
    retry(window, qtbot)
    assert window.ask.asked == [QUESTION]
    assert window.processing.state is State.DONE
    assert texts(window) == ["Primera escena", "Segunda escena", "Tercera escena"]
    assert times(window) == sorted([*ALL, 12_000])
    assert_kept(window)


@pytest.mark.parametrize(
    "heard", [(FIRST, SECOND), (FIRST,), ()], ids=["hasta lo mismo", "menos lejos", "nada"]
)
def test_a_retry_that_fails_again_brings_the_corrections_back(
    window, qtbot, extraction, voice, heard
):
    extraction.cuts = [3, 1]
    voice.attempts = [BROKEN, (heard, ErrorCode.TRANSCRIPTION_FAILED)]
    process(window, qtbot)
    work_on_it(window, qtbot)
    before = (texts(window), shown(window))
    retry(window, qtbot)
    assert window.processing.state is State.PARTIAL
    assert (texts(window), shown(window)) == before
    assert window.review.review.corrected
    assert_kept(window)


def test_a_cancelled_retry_brings_everything_back(window, qtbot, voice):
    voice.attempts = [BROKEN, ((FIRST,), WAIT)]
    process(window, qtbot)
    work_on_it(window, qtbot)
    before = (texts(window), shown(window))
    window.show_stage(1)
    window.processing_page.retry.click()
    qtbot.waitUntil(lambda: voice.calls == 2, timeout=10_000)
    window.processing_page.cancel.click()
    settle(window, qtbot)
    assert window.processing.state is State.PARTIAL and window.processing.result.cancelled
    assert (texts(window), shown(window)) == before
    assert_kept(window)


def test_a_retry_that_cannot_even_run_keeps_everything(window, qtbot, voice, monkeypatch):
    voice.attempts = [BROKEN]
    process(window, qtbot)
    work_on_it(window, qtbot)
    before = (texts(window), shown(window))

    def broken(*_args, **_kwargs):
        raise VideoScriptioError(ErrorCode.WORKSPACE_FAILED)

    monkeypatch.setattr(window.processing._process, "execute", broken)
    retry(window, qtbot)
    assert window.processing.state is State.PARTIAL and window.processing.error
    assert (texts(window), shown(window)) == before


def test_two_retries_in_a_row_neither_duplicate_nor_lose(window, qtbot, extraction, voice):
    extraction.cuts = [2, 4]
    process(window, qtbot)
    work_on_it(window, qtbot)
    # A mano sobre un fotograma que la extracción traerá después: debe quedar una sola vez.
    capture_at(window, qtbot, 15_000)
    window.review.include("c000015000", False)

    retry(window, qtbot)
    assert window.processing.state is State.PARTIAL
    assert times(window) == [0, 5000, 10_000, 12_000, 15_000]
    window.show_stage(2)
    window.review.include("c000010000", False)

    retry(window, qtbot)
    assert window.processing.state is State.DONE
    assert times(window) == sorted([*ALL, 12_000])
    excluded = [c.id for c in window.review.review.captures if not c.included]
    assert excluded == ["c000000000", "c000010000", "c000015000"]
    assert texts(window)[0] == "Primera, corregida"
    assert_kept(window)


def test_a_capture_that_arrives_after_the_retry_is_kept(window, qtbot, extraction):
    extraction.cuts = [2]
    process(window, qtbot)
    window.show_stage(2)
    window.review.move_to(12_000)
    window.review_page.capture.click()
    window.review.load()  # el reintento termina antes de que llegue la captura
    qtbot.waitUntil(lambda: not window.review.capturing, timeout=10_000)
    assert 12_000 in times(window)


def test_manual_captures_go_out_in_the_export(window, qtbot, extraction, isolated):
    extraction.cuts = [2]
    process(window, qtbot)
    work_on_it(window, qtbot)
    retry(window, qtbot)
    window.show_stage(3)
    qtbot.waitUntil(lambda: window.export.plan is not None, timeout=5000)
    for fmt in (F.PDF, F.MARKDOWN, F.TXT, F.SRT, F.PNG, F.ZIP):
        window.export.toggle(fmt, fmt in (F.TXT, F.PNG))
    window.export_page.start.click()
    qtbot.waitUntil(lambda: window.export.state is ExportState.DONE, timeout=60_000)
    images = sorted(path.name for path in Path(isolated.output_dir).rglob("*.png"))
    assert [name.split("_")[1] for name in images] == [
        "00-05.png",
        "00-10.png",
        "00-12.png",  # la de la persona
        "00-15.png",
        "00-20.png",
        "00-25.png",
    ]
    [text] = Path(isolated.output_dir).rglob("*.txt")
    assert "Primera, corregida" in text.read_text("utf-8-sig")


def test_only_what_the_retry_brings_is_pending_again(window, qtbot, extraction):
    extraction.cuts = [2, 2]
    process(window, qtbot)
    work_on_it(window, qtbot)
    window.session.mark_saved()  # como después de exportar todo
    retry(window, qtbot)  # no llega más lejos: nada nuevo
    assert not window.session.has_unsaved_changes
    retry(window, qtbot)
    assert window.session.unsaved_captures and not window.session.unsaved_text


def test_a_correction_still_in_the_editor_also_counts(window, qtbot, voice):
    voice.attempts = [BROKEN]
    process(window, qtbot)
    window.show_stage(2)
    window.review_page.edit.click()
    transcript = window.review_page.transcript
    transcript.edit(transcript.model().index(0))
    transcript.viewport().findChild(QPlainTextEdit).setPlainText("A medio escribir")
    window.ask.answer = False
    retry(window, qtbot)
    assert window.ask.asked == [QUESTION]
    assert texts(window)[0] == "A medio escribir"


def test_processing_again_starts_the_review_from_scratch(window, qtbot, extraction):
    extraction.cuts = [2]
    process(window, qtbot)
    work_on_it(window, qtbot)
    window.show_stage(2)
    window.review_page.configure.click()
    window.configure_page.start.click()  # pregunta por lo pendiente y la persona acepta
    settle(window, qtbot)
    assert window.processing.state is State.DONE
    assert texts(window)[0] == "Primera escena"
    assert times(window) == ALL
    assert all(c.included for c in window.review.review.captures)


def test_the_real_question_starts_on_cancel(window, qtbot, voice):
    voice.attempts = [BROKEN]
    process(window, qtbot)
    window.show_stage(2)
    window.review.edit("s000001", "Primera, corregida")
    del window.ask  # el cuadro de verdad
    seen: list[tuple[object, ...]] = []

    def answer() -> None:
        box = QApplication.activeModalWidget()
        if not isinstance(box, QMessageBox):
            QTimer.singleShot(50, answer)
            return
        buttons = {button.text(): button for button in box.buttons()}
        focused = box.focusWidget()
        seen.append((box.text(), box.informativeText(), sorted(buttons), focused.text()))
        buttons["Cancelar"].click()

    QTimer.singleShot(50, answer)
    retry(window, qtbot)
    window.ask = lambda *_: True
    assert seen == [(QUESTION[0], QUESTION[1], ["Cancelar", "Reintentar"], "Cancelar")]
    assert window.processing.state is State.PARTIAL and voice.calls == 1
    assert texts(window)[0] == "Primera, corregida"
