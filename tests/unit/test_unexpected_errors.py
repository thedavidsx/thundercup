"""TC-008: las fallas no previstas dejan rastro (tipo, módulo y línea) y nunca su mensaje."""

from __future__ import annotations

import logging
import subprocess
import sys

from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.timeline import format_clock
from videoscriptio.infrastructure.logging.events import LoggingJournal
from videoscriptio.presentation.viewmodels.background import BackgroundTasks

PRIVATE_PATH = "/home/ana/clave-secreta.mp4"


def raised(error: BaseException) -> BaseException:
    try:
        raise error
    except BaseException as caught:
        return caught


def recorded(caplog, error: BaseException, job: str = "") -> str:
    caplog.set_level(logging.INFO, "videoscriptio")
    caplog.clear()
    LoggingJournal().failure(error, job=job)
    assert len(caplog.messages) == 1
    return caplog.messages[0]


def test_it_points_to_the_deepest_module_of_the_product(caplog):
    try:
        format_clock("no es un número")  # type: ignore[arg-type]
    except TypeError as error:
        line = recorded(caplog, error, job="abc123")
    start = "unexpected_error job=abc123 type=TypeError module=videoscriptio.domain.timeline line="
    assert line.startswith(start), line
    assert line.removeprefix(start).isdigit()
    assert "número" not in line


def test_a_failure_outside_the_product_keeps_its_own_place(caplog):
    line = recorded(caplog, raised(OSError(PRIVATE_PATH)))
    assert line.startswith(f"unexpected_error type=OSError module={__name__} line="), line
    assert "secreta" not in line and "/home" not in line


def test_a_type_name_that_is_not_an_identifier_is_not_written(caplog):
    hostile = type(PRIVATE_PATH, (Exception,), {})
    assert "type=invalid " in recorded(caplog, raised(hostile()))


def test_an_error_without_a_traceback_is_still_recorded(caplog):
    assert recorded(caplog, ValueError(PRIVATE_PATH)) == "unexpected_error type=ValueError"


def test_background_tasks_report_only_what_was_not_foreseen(qtbot):
    reported: list[BaseException] = []
    codes: list[ErrorCode] = []
    tasks = BackgroundTasks(report=reported.append)

    def foreseen() -> None:
        raise VideoScriptioError(ErrorCode.ENGINE_FAILED)

    def unforeseen() -> None:
        raise ZeroDivisionError(PRIVATE_PATH)

    for work in (foreseen, unforeseen):
        tasks.submit(work, lambda _result: None, codes.append)
    qtbot.waitUntil(lambda: len(codes) == 2, timeout=5000)
    assert sorted(codes) == [ErrorCode.ENGINE_FAILED, ErrorCode.UNEXPECTED]
    assert [type(error) for error in reported] == [ZeroDivisionError]


# El programa real: `main()` con una ventana falsa cuyo botón falla al pulsarlo.
_PROGRAM = """
import sys
from dataclasses import replace
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
import videoscriptio.bootstrap.main as startup

class Window:
    def show_placed(self):
        def slot():
            raise RuntimeError(sys.argv[2])
        QTimer.singleShot(0, slot)
        QTimer.singleShot(200, QApplication.instance().quit)

class Workspaces:
    def recover(self):
        return 0

class UseCases:
    workspaces = Workspaces()
    ignored_binaries = None

settings = replace(startup.load_settings(), data_dir=Path(sys.argv[1]))
startup.load_settings = lambda: settings
startup.build_use_cases = lambda _settings: UseCases()
startup.build_window = lambda _use_cases, _settings: Window()
code = startup.main()
print("sigue en pie")
raise SystemExit(code)
"""


def test_an_error_in_the_interface_is_recorded_without_its_message(tmp_path):
    result = subprocess.run(
        [sys.executable, "-c", _PROGRAM, str(tmp_path / "datos"), PRIVATE_PATH],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "sigue en pie" in result.stdout
    log = (tmp_path / "datos" / "registro" / "videoscriptio.log").read_text("utf-8")
    assert "unexpected_error type=RuntimeError module=__main__ line=" in log
    assert "secreta" not in log
    assert "secreta" not in result.stderr
