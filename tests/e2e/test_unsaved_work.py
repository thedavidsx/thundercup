"""TC-001: nada se elimina sin preguntar. La ventana real, con un motor de voz de guion fijo."""

from __future__ import annotations

from dataclasses import replace

import pytest

from videoscriptio.application.exports.document import ExportFormat as F
from videoscriptio.application.ports.transcription import InstalledModel
from videoscriptio.application.synchronization.process_video import ProcessVideo
from videoscriptio.bootstrap.composition import build_use_cases, build_window
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.options import CaptureMethod
from videoscriptio.domain.segments import RawSegment
from videoscriptio.presentation.viewmodels.export import ExportState
from videoscriptio.presentation.viewmodels.processing import State

pytestmark = pytest.mark.media

SPOKEN = "Frase reservada de la grabación"
BOTH = "Se perderá lo que no has exportado: el texto y las capturas."
TEXT = "Se perderá lo que no has exportado: el texto."
IMAGES = "Se perderá lo que no has exportado: las capturas."


class Silent:
    def record(self, *_args, **_kwargs):
        return None


class ScriptedVoice:
    def execute(self, media, options, workspace, sink, cancellation, collect):
        collect(RawSegment(0, 9000, SPOKEN))
        collect(RawSegment(10_000, 14_000, "Segunda"))
        return "es"


class Dialogs:
    """Reemplaza el cuadro de confirmación: anota lo que se preguntó y contesta."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, str, str]] = []
        self.answer = False

    def __call__(self, title: str, detail: str, accept: str) -> bool:
        self.asked.append((title, detail, accept))
        return self.answer


@pytest.fixture
def isolated(settings, tmp_path):
    return replace(settings, data_dir=tmp_path / "datos", output_dir=tmp_path / "salida")


@pytest.fixture
def window(qtbot, isolated, scenes_video):
    use_cases = build_use_cases(isolated)
    extract = use_cases.process_video._extract_captures
    process_video = ProcessVideo(extract, ScriptedVoice(), Silent())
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
def silent_video(make_video):
    return make_video("mudo.mp4", "-f", "lavfi", "-i", "testsrc2=size=160x120:duration=2")


def process(window, qtbot, **options):
    options = {"method": CaptureMethod.INTERVAL, "interval_ms": 5000} | options
    window.configure.update(**options)
    window.configure_page.start.click()
    qtbot.waitUntil(lambda: window.stages.currentIndex() == 2, timeout=30_000)


def export(window, qtbot, *formats, state=ExportState.DONE):
    """Exporta justo esos formatos (más el ZIP, que viene marcado)."""
    window.show_stage(3)
    qtbot.waitUntil(lambda: window.export.plan is not None, timeout=5000)
    for fmt in (F.PDF, F.MARKDOWN, F.TXT, F.SRT, F.PNG):
        if window.export.available(fmt):
            window.export.toggle(fmt, fmt in formats)
    window.export_page.start.click()
    qtbot.waitUntil(lambda: window.export.state is state, timeout=60_000)


def try_the_three_exits(window, silent_video):
    """Cerrar, abrir otro video y procesar de nuevo, contestando que no. Dice qué preguntó."""
    dialogs: Dialogs = window.ask
    dialogs.asked.clear()
    dialogs.answer = False
    result, review, name = window.processing.result, window.review.review, window.session.media.name
    window.close()
    assert window.isVisible()
    window.session.open(str(silent_video))
    assert not window.session.busy and window.session.media.name == name
    window.show_stage(1)
    window.configure_page.start.click()
    assert not window.processing.running
    assert window.processing.result is result and window.review.review is review
    return dialogs.asked


OUTPUTS = [{"captures": False}, {"transcribe": False}, {}]
OUTPUT_IDS = ["solo texto", "solo imágenes", "ambas"]


@pytest.mark.parametrize("edited", [False, True], ids=["sin edición", "con edición"])
@pytest.mark.parametrize(
    ("options", "lost"), list(zip(OUTPUTS, [TEXT, IMAGES, BOTH], strict=True)), ids=OUTPUT_IDS
)
def test_a_finished_job_without_exporting_asks_on_every_exit(
    window, qtbot, silent_video, options, lost, edited
):
    process(window, qtbot, **options)
    if edited:
        if window.review.review.segments:
            window.review.edit("s000001", "corregida")
        else:
            window.review.include("c000005000", False)
    asked = try_the_three_exits(window, silent_video)
    assert asked == [
        ("Hay trabajo sin exportar", lost, "Cerrar sin exportar"),
        ("¿Reemplazar el video?", lost, "Reemplazar"),
        ("¿Procesar de nuevo?", lost, "Procesar de nuevo"),
    ]
    assert not any(SPOKEN in part for dialog in asked for part in dialog)


@pytest.mark.parametrize(
    ("options", "fmt"),
    [
        ({"captures": False}, F.TXT),
        ({"captures": False}, F.SRT),
        ({"captures": False}, F.MARKDOWN),
        ({}, F.PDF),
        ({"transcribe": False}, F.PNG),
        ({"transcribe": False}, F.PDF),
    ],
    ids=["txt", "srt", "markdown", "pdf con capturas", "solo imágenes png", "pdf sin texto"],
)
def test_after_exporting_the_work_it_does_not_ask(window, qtbot, silent_video, options, fmt):
    process(window, qtbot, **options)
    export(window, qtbot, fmt)
    assert not window.session.has_unsaved_changes
    window.configure_page.start.click()  # procesar de nuevo
    qtbot.waitUntil(lambda: window.processing.state is State.DONE, timeout=30_000)
    assert window.ask.asked == []


def test_after_exporting_closing_and_replacing_do_not_ask(window, qtbot, silent_video):
    process(window, qtbot)
    export(window, qtbot, F.PDF)
    window.show_stage(0)
    window.session.open(str(silent_video))
    qtbot.waitUntil(lambda: window.session.media.name == "mudo.mp4", timeout=10_000)
    window.close()
    assert not window.isVisible()
    assert window.ask.asked == []


def test_exporting_only_images_does_not_save_the_text(window, qtbot, silent_video):
    process(window, qtbot)
    export(window, qtbot, F.PNG)
    assert [detail for _title, detail, _accept in try_the_three_exits(window, silent_video)] == [
        TEXT,
        TEXT,
        TEXT,
    ]


@pytest.mark.parametrize("fmt", [F.TXT, F.SRT, F.MARKDOWN], ids=["txt", "srt", "markdown sin png"])
def test_a_text_only_export_leaves_the_captures_pending(window, qtbot, silent_video, fmt):
    process(window, qtbot)
    export(window, qtbot, fmt)
    asked = try_the_three_exits(window, silent_video)
    assert [detail for _title, detail, _accept in asked] == [IMAGES, IMAGES, IMAGES]
    export(window, qtbot, F.PNG)  # con las imágenes fuera ya no queda nada
    assert not window.session.has_unsaved_changes


class Broken:
    def __init__(self, fmt):
        self.format = fmt

    def export(self, *_args):
        raise VideoScriptioError(ErrorCode.NO_SPACE)


@pytest.mark.parametrize(
    ("broken", "chosen", "lost"),
    [
        (F.TXT, (F.TXT, F.PNG), TEXT),
        (F.PNG, (F.TXT, F.PNG), IMAGES),
        (F.TXT, (F.TXT, F.PDF, F.PNG), None),
    ],
    ids=["falla el texto", "fallan las imágenes", "otro documento con texto salió"],
)
def test_a_partial_export_saves_only_what_came_out(
    window, qtbot, silent_video, broken, chosen, lost
):
    process(window, qtbot)
    window.export._export._exporters[broken] = Broken(broken)
    export(window, qtbot, *chosen, state=ExportState.PARTIAL)
    if lost is None:
        assert not window.session.has_unsaved_changes
        return
    asked = try_the_three_exits(window, silent_video)
    assert [detail for _title, detail, _accept in asked] == [lost, lost, lost]


def test_work_done_after_exporting_is_pending_again(window, qtbot, silent_video):
    process(window, qtbot)
    export(window, qtbot, F.PDF)
    window.show_stage(2)
    window.review.include("c000005000", False)
    assert window.session.has_unsaved_changes
    export(window, qtbot, F.PNG)
    assert not window.session.has_unsaved_changes  # solo cambió la selección de imágenes
    window.show_stage(2)
    window.review.edit("s000001", "otra")
    export(window, qtbot, F.PNG)
    assert [d for _t, d, _a in try_the_three_exits(window, silent_video)] == [TEXT, TEXT, TEXT]


def test_a_capture_that_arrives_during_the_export_is_still_pending(window, qtbot):
    process(window, qtbot)
    window.show_stage(3)
    qtbot.waitUntil(lambda: window.export.plan is not None, timeout=5000)
    window.export_page.start.click()
    # Como una captura manual pedida justo antes: llega cuando la selección ya está congelada.
    window.review.review.add(replace(window.review.review.captures[0], id="c_nueva", time_ms=1))
    qtbot.waitUntil(lambda: window.export.state is ExportState.DONE, timeout=60_000)
    assert window.session.unsaved_captures and not window.session.unsaved_text


def test_an_empty_manual_job_has_nothing_to_lose(window, qtbot):
    process(window, qtbot, transcribe=False, method=CaptureMethod.MANUAL)
    assert not window.session.has_unsaved_changes
    window.review_page.capture.click()
    qtbot.waitUntil(lambda: window.session.has_unsaved_changes, timeout=10_000)
    assert window.session.unsaved_captures and not window.session.unsaved_text


def test_a_cancelled_job_keeps_something_to_lose(window, qtbot):
    window.configure.update(transcribe=False, method=CaptureMethod.INTERVAL, interval_ms=1000)
    window.configure_page.start.click()
    qtbot.waitUntil(lambda: (window.processing.percent or 0) >= 10, timeout=20_000)
    window.processing_page.cancel.click()
    qtbot.waitUntil(lambda: window.processing.state is State.PARTIAL, timeout=10_000)
    window.close()
    assert window.isVisible()
    assert window.ask.asked == [("Hay trabajo sin exportar", IMAGES, "Cerrar sin exportar")]


def test_closing_while_processing_asks_only_once(window, qtbot):
    window.configure.update(transcribe=False, method=CaptureMethod.INTERVAL, interval_ms=1000)
    window.configure_page.start.click()
    qtbot.waitUntil(lambda: (window.processing.percent or 0) >= 10, timeout=20_000)
    window.ask.answer = True
    window.close()
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=10_000)
    assert [title for title, _detail, _accept in window.ask.asked] == ["Hay un proceso en curso"]
    assert "se perderá" in window.ask.asked[0][1]


def test_closing_while_exporting_asks_once_and_says_what_is_lost(window, qtbot):
    process(window, qtbot)
    exporters = window.export._export._exporters
    window.ask.answer = True

    class CloseMeanwhile:
        format = F.PNG

        def export(self, *_args):
            raise VideoScriptioError(ErrorCode.CANCELLED)

    exporters[F.PNG] = CloseMeanwhile()
    window.show_stage(3)
    qtbot.waitUntil(lambda: window.export.plan is not None, timeout=5000)
    window.export_page.start.click()
    window.close()
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=20_000)
    assert [title for title, _detail, _accept in window.ask.asked] == [
        "Hay una exportación en curso"
    ]
    assert window.ask.asked[0][1].endswith(BOTH)
