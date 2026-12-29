from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QProgressBar

from videoscriptio.presentation.components.widgets import Card, Page, button, label
from videoscriptio.presentation.themes import tokens
from videoscriptio.presentation.viewmodels.processing import ProcessingViewModel, State
from videoscriptio.presentation.viewmodels.session import SessionViewModel

HEADINGS = {
    State.RUNNING: "Procesando video",
    State.CANCELLING: "Cancelando",
    State.PARTIAL: "El proceso no terminó",
    State.DONE: "Proceso terminado",
}


class ProcessingPage(Page):
    """Estado de Configurar mientras hay un trabajo en curso (referencia 03)."""

    back_requested = Signal()
    review_requested = Signal()
    retry_requested = Signal()

    def __init__(self, session: SessionViewModel, processing: ProcessingViewModel) -> None:
        super().__init__(tokens.NARROW_WIDTH, 64)
        self._session = session
        self._processing = processing
        self.title = label("", "title", wrap=True)
        self.summary = label("", "muted")
        self.heading = label("", "section")
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.bar.setAccessibleName("Avance del proceso")
        self.status = label("", "muted")
        self.outcome = label("", "note", wrap=True)
        self.cancel = button("Cancelar")
        self.cancel.clicked.connect(processing.cancel)
        self.retry = button("Reintentar", "primary")
        self.retry.clicked.connect(self.retry_requested)
        self.back = button("Volver a configurar")
        self.back.clicked.connect(self.back_requested)
        self.review = button("Revisar lo obtenido")
        self.review.clicked.connect(self.review_requested)
        actions = QHBoxLayout()
        actions.setSpacing(12)
        for action in (self.cancel, self.back, self.review, self.retry):
            actions.addWidget(action)
        actions.addStretch(1)
        card = Card()
        body = card.body
        body.addWidget(self.title)
        body.addSpacing(4)
        body.addWidget(self.summary)
        body.addSpacing(20)
        body.addWidget(self.heading)
        body.addSpacing(20)
        body.addWidget(self.bar)
        body.addSpacing(22)
        body.addWidget(self.status)
        body.addWidget(self.outcome)
        body.addSpacing(20)
        body.addLayout(actions)
        self.column.addWidget(card)
        self.column.addStretch(1)
        processing.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        processing = self._processing
        media, state = self._session.media, processing.state
        self.title.setText(media.name if media else "")
        self.summary.setText(self._session.summary)
        self.heading.setText(HEADINGS.get(state, ""))
        running = processing.running
        self.bar.setVisible(running)
        percent = None if state is State.CANCELLING else processing.percent
        self.bar.setRange(0, 0 if percent is None else 100)
        if percent is not None:
            self.bar.setValue(percent)
        self.status.setVisible(running)
        self.status.setText(processing.status if running else "")
        self.outcome.setText(processing.outcome)
        self.outcome.setVisible(not running and bool(processing.outcome))
        self.cancel.setVisible(running)
        self.cancel.setEnabled(state is State.RUNNING)
        self.retry.setVisible(state is State.PARTIAL)
        self.back.setVisible(not running)
        self.review.setVisible(processing.reviewable)
        if running and not self.cancel.hasFocus():
            self.cancel.setFocus(Qt.FocusReason.OtherFocusReason)
