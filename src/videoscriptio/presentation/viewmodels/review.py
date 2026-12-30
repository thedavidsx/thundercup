from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from videoscriptio.application.captures.add_capture import AddCapture
from videoscriptio.application.exports.ai_text import build_ai_text
from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.application.synchronization.review import Review, describe_lost
from videoscriptio.application.video.read_waveform import ReadWaveform
from videoscriptio.domain.captures import Capture
from videoscriptio.domain.errors import ErrorCode
from videoscriptio.domain.job import JobResult
from videoscriptio.domain.segments import Segment
from videoscriptio.presentation.viewmodels.background import BackgroundTasks, Task
from videoscriptio.presentation.viewmodels.messages import message
from videoscriptio.presentation.viewmodels.processing import ProcessingViewModel
from videoscriptio.presentation.viewmodels.session import SessionViewModel


class ReviewViewModel(QObject):
    """Texto e imágenes enlazados por el tiempo del reproductor."""

    segments_changed = Signal()
    captures_changed = Signal()
    active_changed = Signal()
    waveform_changed = Signal()
    status_changed = Signal()

    def __init__(
        self,
        tasks: BackgroundTasks,
        session: SessionViewModel,
        processing: ProcessingViewModel,
        add_capture: AddCapture,
        read_waveform: ReadWaveform,
    ) -> None:
        super().__init__()
        self._tasks = tasks
        self._session = session
        self._processing = processing
        self._add_capture = add_capture
        self._read_waveform = read_waveform
        self._waveform_task: Task | None = None
        self._waveform_cancel = CancellationSource()
        self.review = Review(JobResult())
        self.waveform: tuple[float, ...] = ()
        self.query = ""
        self.position_ms = 0
        self.active_segment: str | None = None
        self.current_capture: str | None = None
        self.capturing = False
        self.error = ""
        session.replaced.connect(self._new_video)
        processing.discarded.connect(self._forget_job)

    # --- datos para la vista

    @property
    def shows_text(self) -> bool:
        return self._processing.options.transcribe

    @property
    def shows_captures(self) -> bool:
        return self._processing.options.captures

    @property
    def segments(self) -> tuple[Segment, ...]:
        return self.review.search(self.query)

    @property
    def empty_text(self) -> str:
        if self.review.segments:
            return "" if self.segments else "Sin coincidencias."
        if self._processing.result.silent:
            return "No se detectó voz en el audio."
        return "La transcripción no se completó."

    @property
    def counter(self) -> str:
        return f"{self.review.included_count} de {len(self.review.captures)} seleccionadas"

    @property
    def all_included(self) -> bool:
        return self.review.included_count == len(self.review.captures)

    @property
    def text_for_ai(self) -> str:
        """El texto de Revisar, con las correcciones, en párrafos con el tiempo al comienzo."""
        media = self._session.media
        return build_ai_text(self.review.segments, media.duration_ms if media else 0)

    @property
    def lost_text(self) -> str:
        """Las correcciones que no calzaron al transcribir de nuevo. Vacío si no hay."""
        media = self._session.media
        return describe_lost(self.review.lost, media.duration_ms if media else 0)

    def thumbnail_path(self, capture: Capture) -> str:
        workspace = self._processing.workspace
        return workspace.path(capture.thumbnail) if workspace else ""

    # --- acciones

    def load(self) -> None:
        """Muestra el resultado actual. Tras un reintento se conserva lo que hizo la persona."""
        self.review.reload(self._processing.result)
        self.query, self.error = "", ""
        self.segments_changed.emit()
        self.captures_changed.emit()
        self.status_changed.emit()
        self.move_to(self.position_ms, force=True)

    def move_to(self, position_ms: int, *, force: bool = False) -> None:
        self.position_ms = position_ms
        segment = self.review.segment_at(position_ms)
        capture = self.review.capture_at(position_ms)
        active = segment.id if segment else None
        current = capture.id if capture else None
        if force or (active, current) != (self.active_segment, self.current_capture):
            self.active_segment, self.current_capture = active, current
            self.active_changed.emit()

    def search(self, query: str) -> None:
        self.query = query
        self.segments_changed.emit()

    def edit(self, segment_id: str, text: str) -> None:
        if self.review.edit(segment_id, text):
            self._session.mark_changed(captures=False)
            self.segments_changed.emit()

    def include(self, capture_id: str, included: bool) -> None:
        if self.review.include(capture_id, included):
            self._session.mark_changed(text=False)
            self.captures_changed.emit()

    def toggle_all(self) -> None:
        self.review.include_all(not self.all_included)
        self._session.mark_changed(text=False, captures=bool(self.review.captures))
        self.captures_changed.emit()

    def capture_now(self) -> None:
        media, workspace = self._session.media, self._processing.workspace
        if media is None or workspace is None or self.capturing:
            return
        self.capturing, self.error = True, ""
        self.status_changed.emit()
        position, review = self.position_ms, self.review

        def done(capture: Capture) -> None:
            self.capturing = False
            if review is self.review:  # sigue siendo el mismo trabajo
                review.add(capture)
                self._session.mark_changed(text=False)
                self.captures_changed.emit()
                self.move_to(self.position_ms, force=True)
            self.status_changed.emit()

        def failed(code: ErrorCode) -> None:
            self.capturing, self.error = False, message(code)
            self.status_changed.emit()

        self._tasks.submit(
            lambda: self._add_capture.execute(media, position, workspace), done, failed
        )

    def close(self) -> None:
        self._waveform_cancel.request()

    # --- internos

    def _forget_job(self) -> None:
        self.review = Review(JobResult())

    def _new_video(self) -> None:
        self._waveform_cancel.request()
        if self._waveform_task:
            self._waveform_task.abandon()
        self.waveform, self.position_ms = (), 0
        self.capturing = False
        self.waveform_changed.emit()
        media = self._session.media
        if media is None or not media.has_audio:
            return
        cancellation = self._waveform_cancel = CancellationSource()

        def done(peaks: tuple[float, ...]) -> None:
            self.waveform = peaks
            self.waveform_changed.emit()

        # Si falla queda la barra de tiempo, que cumple la misma función.
        self._waveform_task = self._tasks.submit(
            lambda: self._read_waveform.execute(media, cancellation), done, lambda _code: None
        )
