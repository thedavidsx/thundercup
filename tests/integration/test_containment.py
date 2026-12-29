"""S03 y S04 en Windows: el Job Object cierra lo que el proceso lance, aunque el programa caiga."""

from __future__ import annotations

import subprocess
import sys
import threading
import time

import pytest

from tests.support.processes import descendants, is_alive, wait_until_gone
from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.infrastructure.media.process import ProcessRunner

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="el Job Object es de Windows")

# Un lanzador como el de Chocolatey: el proceso visible lanza a otro que hace el trabajo.
LAUNCHER = (
    "import subprocess, sys, time\n"
    "inner = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'], {streams})\n"
    "print(inner.pid, flush=True)\n"
    "{ending}"
)


def launcher(*, streams: str = "", ending: str = "time.sleep(120)\n") -> list[str]:
    return [sys.executable, "-c", LAUNCHER.format(streams=streams, ending=ending)]


def read_pid(output: list[bytes]) -> int:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        words = b"".join(output).split()
        if words:
            return int(words[0])
        time.sleep(0.02)
    raise AssertionError("el lanzador no informó a su hijo")


def test_cancelling_also_closes_what_the_process_launched_and_does_not_hang():
    """El hijo comparte la tubería de salida: si solo muere el padre, la lectura no termina."""
    output: list[bytes] = []
    source = CancellationSource()
    outcome: list[BaseException | None] = []

    def run() -> None:
        try:
            ProcessRunner().stream(
                launcher(), output.append, timeout_s=60, cancellation=source, live=True
            )
            outcome.append(None)
        except VideoScriptioError as error:
            outcome.append(error)

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    inner = read_pid(output)
    assert is_alive(inner)
    start = time.monotonic()
    source.request()
    worker.join(10)
    try:
        assert not worker.is_alive(), "cancelar quedó esperando la salida del proceso hijo"
        assert time.monotonic() - start < 3
        assert isinstance(outcome[0], VideoScriptioError)
        assert outcome[0].code is ErrorCode.CANCELLED
        assert wait_until_gone({inner}) == set()
    finally:
        # Si la prueba falló, no deja al hijo durmiendo dos minutos.
        subprocess.run(["taskkill", "/F", "/PID", str(inner)], check=False, capture_output=True)  # noqa: S607


def test_a_time_out_also_closes_what_the_process_launched():
    output: list[bytes] = []
    holder: list[int] = []

    def keep(chunk: bytes) -> None:
        output.append(chunk)
        holder.append(read_pid(output))

    start = time.monotonic()
    with pytest.raises(VideoScriptioError) as caught:
        ProcessRunner().stream(launcher(), keep, timeout_s=1.5, live=True)
    assert caught.value.code is ErrorCode.ENGINE_TIMEOUT
    assert time.monotonic() - start < 8, "el plazo vencido quedó esperando al proceso hijo"
    assert wait_until_gone({holder[0]}) == set()


def test_what_a_finished_process_left_behind_is_closed():
    output: list[bytes] = []
    streams = "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL"
    ProcessRunner().stream(
        launcher(streams=streams, ending=""), output.append, timeout_s=30, live=True
    )
    assert wait_until_gone({read_pid(output)}) == set()


def test_a_native_launcher_that_starts_its_child_at_once_is_also_contained():
    """cmd lanza a ping en milisegundos: el Job tiene que alcanzarlo igual."""
    before = descendants()
    stragglers: set[int] = set()
    for _ in range(8):
        source = CancellationSource()
        threading.Timer(0.6, source.request).start()
        with pytest.raises(VideoScriptioError):
            ProcessRunner().stream(
                ["cmd", "/c", "ping -n 120 127.0.0.1 >nul"],
                lambda _chunk: None,
                timeout_s=30,
                cancellation=source,
            )
        stragglers |= wait_until_gone(descendants() - before, 3)
    assert stragglers == set()


OWNER = (
    "import os, sys, threading\n"
    "from videoscriptio.infrastructure.media.process import ProcessRunner\n"
    "def on_output(chunk):\n"
    "    print(chunk.split()[0].decode(), flush=True)\n"
    "    os._exit(1)\n"
    "command = [sys.executable, '-c', {code!r}]\n"
    "ProcessRunner().stream(command, on_output, timeout_s=60, live=True)\n"
)


def test_if_the_program_falls_the_system_closes_the_auxiliary_and_its_children():
    """Simula la caída de VideoScriptio: el dueño muere de golpe con el trabajo en marcha."""
    # Con el trabajo en marcha el dueño informa el pid del hijo del lanzador y cae.
    code = LAUNCHER.format(streams="", ending="time.sleep(120)\n")
    owner = subprocess.run(
        [sys.executable, "-c", OWNER.format(code=code)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert owner.returncode == 1, owner.stderr
    inner = int(owner.stdout.split()[0])
    assert wait_until_gone({inner}) == set(), "el hijo del lanzador sobrevivió a la caída"


def test_memory_is_bounded():
    runner = ProcessRunner(max_memory=300 * 1024 * 1024)
    code = "import time; time.sleep(0.3); bytearray(1024 ** 3)"
    with pytest.raises(VideoScriptioError) as caught:
        runner.run([sys.executable, "-c", code], timeout_s=20, max_output=10)
    assert caught.value.code is ErrorCode.ENGINE_FAILED
