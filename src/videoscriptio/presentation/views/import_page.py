from __future__ import annotations

from PySide6.QtWidgets import QFileDialog

from videoscriptio.presentation.components.widgets import Card, DropZone, Page, label
from videoscriptio.presentation.themes import tokens
from videoscriptio.presentation.viewmodels.session import SessionViewModel

VIDEO_FILTER = "Videos (*.mp4 *.m4v *.mov *.mkv *.webm);;Todos los archivos (*)"


class ImportPage(Page):
    def __init__(self, session: SessionViewModel) -> None:
        super().__init__(tokens.NARROW_WIDTH, 64)
        self._session = session
        self.zone = DropZone()
        self.zone.choose_requested.connect(self.choose)
        self.zone.source_dropped.connect(session.open)
        self.status = label("Leyendo el video…", "note")
        self.error = label("", "error", wrap=True)
        card = Card()
        card.body.addWidget(self.zone)
        self.column.addWidget(label("Importar un video", "title"))
        self.column.addWidget(self.error)
        self.column.addWidget(card)
        self.column.addWidget(self.status)
        self.column.addStretch(1)
        session.changed.connect(self.refresh)
        self.zone.choose.setFocus()
        self.refresh()

    def choose(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Elegir video", "", VIDEO_FILTER)
        if path:
            self._session.open(path)

    def refresh(self) -> None:
        self.status.setVisible(self._session.busy)
        self.zone.choose.setEnabled(not self._session.busy)
        self.error.setText(self._session.error)
        self.error.setVisible(bool(self._session.error))
