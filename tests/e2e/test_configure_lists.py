"""TC-032: las opciones de Configurar, elegidas en sus listas como lo hace la persona.

Las demás pruebas cambian las opciones con `configure.update(...)`, que no pasa por Qt: un valor
que vuelve de la lista con otro tipo no se notaba.
"""

from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtCore import Qt

from tests.support.synthetic_model import PHRASE, build
from videoscriptio.application.synchronization.process_video import ProcessVideo
from videoscriptio.bootstrap.composition import build_use_cases, build_window
from videoscriptio.domain.captures import CaptureOrigin
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.options import CaptureMethod
from videoscriptio.presentation.components.gallery import CAPTURE
from videoscriptio.presentation.viewmodels.processing import State

pytestmark = pytest.mark.media

SEEN, TIMED = CaptureOrigin.VISUAL, CaptureOrigin.INTERVAL
VOICE = Path(__file__).parents[1] / "resources" / "voz.ogg"


@pytest.fixture(scope="module")
def spoken_scenes(make_video):
    """30 s con voz y tres pantallas quietas, distintas desde los 0, 10 y 20 s."""
    boxes = (
        "drawbox=c=0xC08040:t=fill:enable='gte(t,10)',"
        "drawbox=x=40:y=40:w=240:h=160:c=0xE0F0E0:t=fill:enable='gte(t,20)'"
    )
    return make_video(
        "escenas con voz.mp4",
        "-f", "lavfi", "-i", "color=0x305080:size=320x240:rate=30:duration=30",
        "-i", str(VOICE), "-vf", boxes,
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac",
    )  # fmt: skip


@pytest.fixture(scope="module")
def model(tmp_path_factory):
    return build(tmp_path_factory.mktemp("modelo-listas") / "mini")


@pytest.fixture
def use_cases(settings, tmp_path):
    # Datos propios: elegir el modelo queda en las preferencias y no debe llegar a otras pruebas.
    isolated = replace(settings, data_dir=tmp_path / "datos")
    return build_use_cases(isolated), isolated


@pytest.fixture
def window(qtbot, use_cases, spoken_scenes):
    window = build_window(*use_cases)
    # Desde el comienzo: pytest-qt cierra la ventana antes de que este fixture termine.
    window.ask = lambda *_: True
    qtbot.addWidget(window)
    window.show()
    window.session.open(str(spoken_scenes))
    qtbot.waitUntil(lambda: window.session.media is not None, timeout=10_000)
    window.show_stage(1)
    yield window
    window.close()
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=10_000)


def choose(qtbot, combo, text):
    """Abre la lista y confirma la opción con Intro."""
    index = combo.findText(text)
    assert index >= 0, text
    assert combo.isVisible() and combo.isEnabled()
    combo.showPopup()
    view = combo.view()
    view.setCurrentIndex(view.model().index(index, 0))
    qtbot.keyClick(view, Qt.Key.Key_Return)
    assert combo.currentText() == text


def only_captures(page):
    page.transcribe.click()
    assert not page.transcribe.isChecked()


def process(window, qtbot):
    assert window.configure_page.start.isEnabled()
    window.configure_page.start.click()
    qtbot.waitUntil(lambda: window.processing.state in (State.DONE, State.PARTIAL), timeout=60_000)
    assert window.processing.error == ""
    assert window.processing.result.incidents == ()
    assert window.processing.state is State.DONE
    return window.processing.result


def check_screen(page, method):
    interval = method in (CaptureMethod.HYBRID, CaptureMethod.INTERVAL)
    assert page.interval_row.isVisible() is interval
    assert page.similar_row.isVisible() is (method is not CaptureMethod.MANUAL)
    if method is not CaptureMethod.MANUAL:
        assert page.skip_similar.isChecked() is (method is not CaptureMethod.INTERVAL)
    assert page.method.toolTip() == page.method.currentData(Qt.ItemDataRole.ToolTipRole)


# Texto de la lista, método y lo que se captura con el intervalo por omisión de 15 s:
# segundo y origen de cada imagen.
METHODS = (
    ("Híbrido", CaptureMethod.HYBRID, [(0, SEEN), (10, SEEN), (20, SEEN)]),
    ("Cambio visual", CaptureMethod.VISUAL, [(0, SEEN), (10, SEEN), (20, SEEN)]),
    ("Intervalo", CaptureMethod.INTERVAL, [(0, TIMED), (15, TIMED)]),
    ("Manual", CaptureMethod.MANUAL, []),
)


@pytest.mark.parametrize(("text", "method", "expected"), METHODS, ids=[m[1] for m in METHODS])
def test_each_method_of_the_list_processes_the_video(window, qtbot, text, method, expected):
    page = window.configure_page
    only_captures(page)
    choose(qtbot, page.method, text)
    assert window.configure.options.method is method
    check_screen(page, method)
    result = process(window, qtbot)
    captures = result.captures
    assert [(round(c.time_ms / 1000), c.origin) for c in captures] == expected
    if captures:
        # La galería también lee objetos a través de Qt: el origen no puede volver como `str`.
        shown = window.review_page.gallery.captures.index(0).data(CAPTURE)
        assert shown == captures[0] and type(shown.origin) is CaptureOrigin


def test_the_screen_follows_every_change_of_method(window, qtbot):
    page = window.configure_page
    for text in ("Intervalo", "Cambio visual", "Manual", "Híbrido", "Intervalo", "Manual"):
        method = next(m for label, m, _ in METHODS if label == text)
        choose(qtbot, page.method, text)
        assert window.configure.options.method is method
        check_screen(page, method)


INTERVALS = (("5", 5), ("10", 10), ("15", 15), ("30", 30), ("60", 60), ("Personalizado", 7))


@pytest.mark.parametrize(("text", "seconds"), INTERVALS, ids=[i[0] for i in INTERVALS])
def test_each_interval_of_the_list_processes_the_video(window, qtbot, text, seconds):
    page = window.configure_page
    only_captures(page)
    choose(qtbot, page.method, "Intervalo")
    choose(qtbot, page.interval, text)
    assert page.custom_interval.isVisible() is (text == "Personalizado")
    if text == "Personalizado":
        page.custom_interval.selectAll()
        qtbot.keyClicks(page.custom_interval, str(seconds))
    assert window.configure.options.interval_ms == seconds * 1000
    assert type(window.configure.options.interval_ms) is int
    captures = process(window, qtbot).captures
    assert [c.time_ms for c in captures] == list(range(0, 30_000, seconds * 1000))


LANGUAGES = (("Automático", None), ("Español", "es"), ("Inglés", "en"), ("Portugués", "pt"))


@pytest.mark.parametrize(("text", "language"), LANGUAGES, ids=[i[0] for i in LANGUAGES])
def test_each_language_of_the_list_transcribes_the_video(
    window, use_cases, model, qtbot, text, language
):
    speech = use_cases[0].speech_model
    speech.use_folder(str(model))
    window.configure.model._installed = speech.installed()
    window.configure.changed.emit()
    page = window.configure_page
    page.captures.click()
    choose(qtbot, page.language, text)
    assert window.configure.options.language == language
    assert type(window.configure.options.language) is type(language)
    result = process(window, qtbot)
    # El modelo en miniatura es solo de inglés: prueba que el flujo termina, no el reconocimiento.
    assert PHRASE in [s.text for s in result.segments]
    assert window.processing.options.language == language


class FailsOnce:
    """La extracción real, cortada después de la primera captura en el primer intento."""

    def __init__(self, real):
        self.real = real
        self.pending = True

    def execute(self, media, options, workspace, sink, cancellation, collect):
        cut, self.pending = self.pending, False

        def limited(capture):
            collect(capture)
            if cut:
                raise VideoScriptioError(ErrorCode.ENGINE_FAILED)

        self.real.execute(media, options, workspace, sink, cancellation, limited)


def test_retry_after_a_capture_failure_finishes(window, qtbot):
    pipeline: ProcessVideo = window.processing._process
    pipeline._extract_captures = FailsOnce(pipeline._extract_captures)
    page = window.configure_page
    only_captures(page)
    choose(qtbot, page.method, "Intervalo")
    page.start.click()
    qtbot.waitUntil(lambda: window.processing.state is State.PARTIAL, timeout=30_000)
    assert len(window.processing.result.captures) == 1
    window.processing_page.retry.click()
    qtbot.waitUntil(lambda: window.processing.state is State.DONE, timeout=30_000)
    assert window.processing.result.incidents == ()
    assert [c.time_ms for c in window.processing.result.captures] == [0, 15_000]
