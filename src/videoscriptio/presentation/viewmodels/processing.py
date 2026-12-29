from __future__ import annotations

import time
from enum import Enum, auto

from PySide6.QtCore import QObject, Qt, QTimer, Signal

from videoscriptio.application.ports.jobs import Progress, Stage
from videoscriptio.application.ports.workspace import Workspace, WorkspaceProvider
from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.application.synchronization.process_video import ProcessVideo, transcribes
from videoscriptio.domain.errors import ErrorCode
from videoscriptio.domain.job import Incident, JobResult, Task
from videoscriptio.domain.options import ExtractionOptions
from videoscriptio.domain.timeline import format_clock
from videoscriptio.presentation.viewmodels.background import BackgroundTasks
from videoscriptio.presentation.viewmodels.messages import message
from videoscriptio.presentation.viewmodels.session import SessionViewModel

STAGE_TEXT = {
    Stage.PREPARING_AUDIO: "Preparando el audio",
    Stage.TRANSCRIBING: "Transcribiendo audio",
    Stage.DETECTING_CHANGES: "Buscando cambios en la imagen",
    Stage.EXTRACTING_CAPTURES: "Extrayendo capturas",
}
TASK_TEXT = {Task.CAPTURES: "Capturas", Task.TRANSCRIPTION: "Transcripción"}


class State(Enum):
    IDLE = auto()
    RUNNING = auto()
    CANCELLING = auto()
    PARTIAL = auto()
    DONE = auto()


class _Sink(QObject):
    """Lleva el avance del hilo de trabajo al de la interfaz, sin inundarlo."""

    reported = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self._last: tuple[Stage, int | None] | None = None

    def report(self, progress: Progress) -> None:
        percent = None if progress.fraction is None else int(progress.fraction * 100)
        if (progress.stage, percent) != self._last:
            self._last = (progress.stage, percent)
            self.reported.emit(progress)


class ProcessingViewModel(QObject):
    changed = Signal()
    finished = Signal()
    discarded = Signal()  # el trabajo y lo hecho sobre él ya no existen

    def __init__(
        self,
        tasks: BackgroundTasks,
        session: SessionViewModel,
        process_video: ProcessVideo,
        workspaces: WorkspaceProvider,
    ) -> None:
        super().__init__()
        self._tasks = tasks
        self._session = session
        self._process = process_video
        self._workspaces = workspaces
        self._cancellation = CancellationSource()
        self._sink = _Sink()
        self._started = 0.0
        self._options = ExtractionOptions()
        self.workspace: Workspace | None = None
        self.result = JobResult()
        self.progress: Progress | None = None
        self.state = State.IDLE
        self.error = ""
        self._clock = QTimer(self, interval=1000)
        self._clock.timeout.connect(self.changed)
        session.replaced.connect(self.discard)

    @property
    def running(self) -> bool:
        return self.state in (State.RUNNING, State.CANCELLING)

    @property
    def reviewable(self) -> bool:
        if self.state is State.DONE:
            return True  # también en modo manual, que empieza sin imágenes
        return self.state is State.PARTIAL and self.result.has_content

    @property
    def options(self) -> ExtractionOptions:
        """Opciones con que se obtuvo el resultado actual."""
        return self._options

    @property
    def retry_transcribes(self) -> bool:
        """«Reintentar» volvería a transcribir."""
        return transcribes(self._options, self.result)

    @property
    def percent(self) -> int | None:
        if self.progress is None or self.progress.fraction is None:
            return None
        return min(100, int(self.progress.fraction * 100))

    @property
    def status(self) -> str:
        if self.state is State.CANCELLING:
            return "Cancelando y liberando recursos…"
        parts = [STAGE_TEXT[self.progress.stage] if self.progress else "Preparando"]
        if self.percent is not None:
            parts.append(f"{self.percent} %")
        parts.append(format_clock(round((time.monotonic() - self._started) * 1000)))
        return "   ·   ".join(parts)

    @property
    def outcome(self) -> str:
        """Qué se obtuvo y qué no terminó."""
        lines = ["Proceso cancelado." if self.result.cancelled else ""]
        lines += [self._explain(incident) for incident in self.result.incidents]
        lines.append(self.error)
        if self.result.silent:
            lines.append("No se detectó voz en el audio.")
        kept = [
            plural(len(self.result.captures), "captura", "capturas"),
            plural(len(self.result.segments), "segmento de texto", "segmentos de texto"),
        ]
        if any(kept):
            lines.append(f"Se conservó: {' y '.join(part for part in kept if part)}.")
        return "\n".join(line for line in lines if line)

    def start(self, options: ExtractionOptions) -> None:
        if self.running or self._session.media is None:
            return
        self.discard()
        self._options = options
        self._launch(None)

    def retry(self) -> None:
        if self.state is State.PARTIAL:
            self._launch(self.result)

    def cancel(self) -> None:
        if self.state is State.RUNNING:
            self.state = State.CANCELLING
            self._cancellation.request()
            self.changed.emit()

    def discard(self) -> None:
        """Bota el resultado actual y sus archivos."""
        self._cancellation.request()
        if self.running:
            # Lo que siga en curso se limpia solo al terminar; sus avisos ya no interesan.
            self._sink.reported.disconnect(self._advanced)
        elif self.workspace is not None:
            self.workspace.discard()
        self.workspace = None
        self.result, self.progress, self.error = JobResult(), None, ""
        self.state = State.IDLE
        self._clock.stop()
        self.discarded.emit()
        self.changed.emit()

    def _launch(self, previous: JobResult | None) -> None:
        media = self._session.media
        if media is None:
            return
        cancellation = self._cancellation = CancellationSource()
        sink = self._sink = _Sink()
        sink.reported.connect(self._advanced, Qt.ConnectionType.QueuedConnection)
        options, kept = self._options, self.workspace
        self.state, self.error, self.progress = State.RUNNING, "", None
        self._started = time.monotonic()
        self._clock.start()

        def work() -> tuple[Workspace, JobResult]:
            workspace = kept or self._workspaces.create()
            try:
                return workspace, self._process.execute(
                    media, options, workspace, sink, cancellation, previous
                )
            except BaseException:
                if kept is None:
                    workspace.discard()
                raise

        def done(outcome: tuple[Workspace, JobResult]) -> None:
            if cancellation is not self._cancellation or self.state is State.IDLE:
                outcome[0].discard()  # el video cambió mientras tanto
                return
            self._finish(*outcome)

        def failed(code: ErrorCode) -> None:
            if cancellation is self._cancellation and self.state is not State.IDLE:
                self.error = message(code)
                self._settle(State.PARTIAL)

        self._tasks.submit(work, done, failed)
        self.changed.emit()

    def _advanced(self, progress: Progress) -> None:
        self.progress = progress
        self.changed.emit()

    def _finish(self, workspace: Workspace, result: JobResult) -> None:
        # Lo que trajo este trabajo (o este reintento) todavía no se exporta.
        self._session.mark_changed(
            text=result.segments != self.result.segments,
            captures=result.captures != self.result.captures,
        )
        self.workspace, self.result = workspace, result
        complete = not result.cancelled and not result.incidents
        self._settle(State.DONE if complete else State.PARTIAL)

    def _settle(self, state: State) -> None:
        self.state = state
        self._clock.stop()
        self.changed.emit()
        self.finished.emit()

    @staticmethod
    def _explain(incident: Incident) -> str:
        return f"{TASK_TEXT[incident.task]}: {message(incident.code)}"


def plural(count: int, one: str, many: str) -> str:
    return "" if count == 0 else f"{count} {one if count == 1 else many}"
