"""T03: cancelar bajo carga no deja procesos ni archivos a medias."""

import sys
import threading
import time

import pytest

from tests.support.processes import descendants, wait_until_gone
from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.infrastructure.media.process import ProcessRunner


def children() -> set[int]:
    """Procesos descendientes vivos de este, sin contar los terminados.

    Se les da un momento para desaparecer: el sistema retira el proceso un instante después de
    que terminó.
    """
    return wait_until_gone(descendants(), 1)


def cancel_soon(source, delay=0.4):
    threading.Timer(delay, source.request).start()


@pytest.mark.media
def test_cancelling_a_heavy_decode_is_fast_and_clean(binaries):
    before = children()
    source = CancellationSource()
    cancel_soon(source)
    command = [
        str(binaries.ffmpeg), "-v", "error", "-f", "lavfi",
        "-i", "testsrc2=size=1920x1080:rate=60:duration=600", "-f", "null", "-",
    ]  # fmt: skip
    start = time.monotonic()
    with pytest.raises(VideoScriptioError) as caught:
        ProcessRunner().run(command, timeout_s=60, max_output=1000, cancellation=source)
    assert caught.value.code is ErrorCode.CANCELLED
    assert time.monotonic() - start < 2
    assert children() == before


def test_a_process_that_ignores_us_is_killed():
    before = children()
    code = "import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(60)"
    source = CancellationSource()
    cancel_soon(source)
    with pytest.raises(VideoScriptioError):
        ProcessRunner().run(
            [sys.executable, "-c", code], timeout_s=30, max_output=10, cancellation=source
        )
    assert children() == before


def test_an_error_while_consuming_also_ends_the_process():
    before = children()

    def broken(_chunk):
        raise RuntimeError

    with pytest.raises(RuntimeError):
        ProcessRunner().stream(
            [sys.executable, "-c", "while True: print('x' * 1000)"], broken, timeout_s=30
        )
    assert children() == before


@pytest.mark.skipif(sys.platform != "linux", reason="en Windows lo impone el Job Object")
def test_memory_is_bounded():
    runner = ProcessRunner(max_memory=300 * 1024 * 1024)
    code = "import time; time.sleep(0.3); bytearray(1024 ** 3)"
    with pytest.raises(VideoScriptioError) as caught:
        runner.run([sys.executable, "-c", code], timeout_s=20, max_output=10)
    assert caught.value.code is ErrorCode.ENGINE_FAILED


def test_nothing_starts_if_already_cancelled():
    source = CancellationSource()
    source.request()
    with pytest.raises(VideoScriptioError) as caught:
        ProcessRunner().run(["/no/existe"], timeout_s=1, max_output=1, cancellation=source)
    assert caught.value.code is ErrorCode.CANCELLED
