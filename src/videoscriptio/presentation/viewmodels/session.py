from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from videoscriptio.application.video.open_video import OpenVideo
from videoscriptio.domain.errors import ErrorCode
from videoscriptio.domain.media import Media
from videoscriptio.domain.timeline import format_clock
from videoscriptio.presentation.viewmodels.background import BackgroundTasks, Task
from videoscriptio.presentation.viewmodels.messages import message


class SessionViewModel(QObject):
    """El video abierto. Todo lo demás se limpia cuando emite `replaced`."""

    changed = Signal()
    replaced = Signal()
    replace_confirmation_needed = Signal(str)

    def __init__(self, tasks: BackgroundTasks, open_video: OpenVideo) -> None:
        super().__init__()
        self._tasks = tasks
        self._open = open_video
        self._task: Task | None = None
        self.media: Media | None = None
        self.busy = False
        self.error = ""
        # TC-001: lo que se perdería si se descarta el trabajo. Es el único criterio para
        # preguntar al cerrar, al abrir otro video y al procesar de nuevo.
        self.unsaved_text = False
        self.unsaved_captures = False

    @property
    def has_unsaved_changes(self) -> bool:
        return self.unsaved_text or self.unsaved_captures

    @property
    def summary(self) -> str:
        if self.media is None:
            return ""
        audio = "Con audio" if self.media.has_audio else "Sin audio"
        size = f"{self.media.width} × {self.media.height}"
        return f"{format_clock(self.media.duration_ms)}   ·   {size}   ·   {audio}"

    def open(self, source: str, *, confirmed: bool = False) -> None:
        if not source:
            self.error = "Arrastra un solo archivo de video."
            self.changed.emit()
            return
        if self.has_unsaved_changes and not confirmed:
            self.replace_confirmation_needed.emit(source)
            return
        if self._task:
            self._task.abandon()
        self.busy, self.error = True, ""
        self.changed.emit()
        self._task = self._tasks.submit(
            lambda: self._open.execute(source), self._opened, self._failed
        )

    def mark_changed(self, *, text: bool = True, captures: bool = True) -> None:
        """Hay algo nuevo sin exportar."""
        self.unsaved_text = self.unsaved_text or text
        self.unsaved_captures = self.unsaved_captures or captures

    def mark_saved(self, *, text: bool = True, captures: bool = True) -> None:
        """Eso ya se exportó, o se descartó con permiso."""
        self.unsaved_text = self.unsaved_text and not text
        self.unsaved_captures = self.unsaved_captures and not captures

    def _opened(self, media: Media) -> None:
        self.busy, self.media = False, media
        self.mark_saved()
        self.replaced.emit()
        self.changed.emit()

    def _failed(self, code: ErrorCode) -> None:
        # El video anterior, si lo hay, sigue disponible.
        self.busy, self.error = False, message(code)
        self.changed.emit()
