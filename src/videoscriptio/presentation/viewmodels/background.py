"""Trabajo fuera del hilo gráfico. El resultado vuelve por señal al hilo de la interfaz."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import TypeVar

from PySide6.QtCore import QObject, Qt, QThreadPool, Signal

from videoscriptio.domain.errors import ErrorCode, VideoScriptioError

T = TypeVar("T")


class Task:
    """Permite desentenderse de un trabajo: sus avisos atrasados se descartan."""

    def __init__(self) -> None:
        self.abandoned = False

    def abandon(self) -> None:
        self.abandoned = True


class BackgroundTasks(QObject):
    _posted = Signal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(2)
        self._posted.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    def submit(
        self,
        work: Callable[[], T],
        done: Callable[[T], None],
        failed: Callable[[ErrorCode], None],
    ) -> Task:
        task = Task()

        def run() -> None:
            try:
                outcome: Callable[[], None] = partial(done, work())
            except VideoScriptioError as error:
                outcome = partial(failed, error.code)
            except Exception:
                # Un error no previsto se informa como tal, sin mostrar su detalle.
                outcome = partial(failed, ErrorCode.UNEXPECTED)
            self._posted.emit((task, outcome))

        self._pool.start(run)
        return task

    def wait(self, timeout_ms: int = 5000) -> bool:
        return self._pool.waitForDone(timeout_ms)

    def _deliver(self, posted: tuple[Task, Callable[[], None]]) -> None:
        task, outcome = posted
        if not task.abandoned:
            outcome()
