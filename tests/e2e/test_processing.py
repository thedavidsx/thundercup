import itertools
import time
from dataclasses import replace

import pytest
from PySide6.QtCore import QTimer

from tests.support.processes import descendants, wait_until_gone
from tests.support.synthetic_model import build
from videoscriptio.application.ports.jobs import Stage
from videoscriptio.bootstrap.composition import build_use_cases, build_window
from videoscriptio.domain.options import CaptureMethod
from videoscriptio.presentation.viewmodels.processing import State

pytestmark = pytest.mark.media


@pytest.fixture
def window(qtbot, settings, scenes_video):
    window = build_window(build_use_cases(settings), settings)
    # Desde el comienzo: pytest-qt cierra la ventana antes de que este fixture termine.
    window.ask = lambda *_: True
    qtbot.addWidget(window)
    window.show()
    window.session.open(str(scenes_video))
    qtbot.waitUntil(lambda: window.session.media is not None, timeout=10_000)
    yield window
    window.ask = lambda *_: True
    window.close()
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=10_000)


def start(window, interval_ms):
    window.configure.update(
        transcribe=False, method=CaptureMethod.INTERVAL, interval_ms=interval_ms
    )
    window.configure_page.start.click()


def test_six_captures_in_the_reference_video(window, qtbot):
    start(window, 5000)
    qtbot.waitUntil(lambda: window.processing.state is State.DONE, timeout=20_000)
    times = [capture.time_ms for capture in window.processing.result.captures]
    assert times == [0, 5000, 10_000, 15_000, 20_000, 25_000]


def test_the_interface_keeps_responding_and_cancel_keeps_results(window, qtbot, settings):
    ticks = []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(time.monotonic()))
    timer.start(10)
    start(window, 1000)
    qtbot.waitUntil(lambda: (window.processing.percent or 0) >= 10, timeout=20_000)
    assert window.reachable() == {1}
    window.processing_page.cancel.click()
    assert window.processing.state is State.CANCELLING
    qtbot.waitUntil(lambda: window.processing.state is State.PARTIAL, timeout=5000)
    gaps = [after - before for before, after in itertools.pairwise(ticks)]
    assert max(gaps) < 0.25
    assert "Proceso cancelado" in window.processing_page.outcome.text()
    kept = len(window.processing.result.captures)
    assert kept >= 2
    window.processing_page.retry.click()
    qtbot.waitUntil(lambda: window.processing.state is State.DONE, timeout=60_000)
    assert len(window.processing.result.captures) == 30


def test_a_new_video_removes_the_previous_files(window, qtbot, settings, make_video):
    start(window, 10_000)
    qtbot.waitUntil(lambda: window.processing.state is State.DONE, timeout=20_000)
    folder = settings.data_dir / "trabajos" / f"job-{window.processing.workspace.id}"
    assert folder.is_dir()
    silent = make_video("mudo.mp4", "-f", "lavfi", "-i", "testsrc2=size=160x120:duration=2")
    window.session.open(str(silent), confirmed=True)
    qtbot.waitUntil(lambda: window.session.media.name == "mudo.mp4", timeout=10_000)
    assert not folder.exists()
    assert window.processing.state is State.IDLE


def test_closing_while_extracting_leaves_no_ffmpeg(window, qtbot):
    before = descendants()
    start(window, 1000)
    qtbot.waitUntil(lambda: bool(descendants() - before), timeout=20_000)
    window.ask = lambda *_: True
    window.close()
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=10_000)
    assert wait_until_gone(descendants() - before, 5) == set()


@pytest.fixture(scope="module")
def model(tmp_path_factory):
    return build(tmp_path_factory.mktemp("modelo") / "mini")


def test_closing_while_transcribing_leaves_no_voice_process(
    qtbot, settings, scenes_video, model, tmp_path
):
    # Datos propios: elegir el modelo queda en las preferencias y no debe llegar a otras pruebas.
    isolated = replace(settings, data_dir=tmp_path / "datos")
    use_cases = build_use_cases(isolated)
    use_cases.speech_model.use_folder(str(model))
    window = build_window(use_cases, isolated)
    qtbot.addWidget(window)
    window.show()
    window.session.open(str(scenes_video))
    qtbot.waitUntil(lambda: window.session.media is not None, timeout=10_000)
    window.configure.model._installed = use_cases.speech_model.installed()
    before = descendants()
    window.configure.update(transcribe=True, captures=False)
    window.configure_page.start.click()

    def worker_running():
        progress = window.processing.progress
        return progress is not None and progress.stage is Stage.TRANSCRIBING

    qtbot.waitUntil(worker_running, timeout=20_000)
    qtbot.waitUntil(lambda: bool(descendants() - before), timeout=20_000)
    window.ask = lambda *_: True
    window.close()
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=10_000)
    assert wait_until_gone(descendants() - before, 5) == set()


def test_closing_while_running_asks_first(window, qtbot):
    start(window, 1000)
    qtbot.waitUntil(lambda: window.processing.percent is not None, timeout=20_000)
    window.ask = lambda *_: False
    window.close()
    assert window.isVisible()
    assert window.processing.running
    window.ask = lambda *_: True
    window.close()
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=10_000)
