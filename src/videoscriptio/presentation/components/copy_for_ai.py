"""Botón «Copiar para una IA»: deja el texto en el portapapeles y dice qué copió.

Todo ocurre en este equipo: el programa no envía nada, la persona pega donde quiera.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from videoscriptio.presentation.components.widgets import button, label

NO_TEXT = "No hay texto para copiar."


class CopyForAi(QWidget):
    """El aviso queda a la vista hasta que cambie el texto o se copie de nuevo."""

    def __init__(self, source: Callable[[], str]) -> None:
        super().__init__()
        self._source = source
        self._copied = ""
        self.copy: QPushButton = button("Copiar para una IA")
        self.copy.setToolTip(
            "Copia la transcripción en párrafos, con el tiempo al comienzo de cada uno. "
            "Sin imágenes. No se envía a ningún sitio: tú decides dónde pegarla."
        )
        self.copy.setAccessibleDescription("Copia el texto al portapapeles")
        self.copy.clicked.connect(self.copy_now)
        self.feedback: QLabel = label("", "meta")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        row.addWidget(self.copy)
        row.addWidget(self.feedback, 1)

    def copy_now(self) -> None:
        text = self._source()
        if not text:
            self.feedback.setText(NO_TEXT)
            return
        clipboard = QGuiApplication.clipboard()
        if clipboard is None:
            self.feedback.setText("No se pudo acceder al portapapeles.")
            return
        clipboard.setText(text)
        self._copied = text
        paragraphs = text.count("\n\n") + 1
        self.feedback.setText(
            f"Copiado: {paragraphs} {'párrafo' if paragraphs == 1 else 'párrafos'}. "
            "Pégalo donde quieras."
        )

    def refresh(self) -> None:
        """Si el texto cambió desde que se copió, el aviso ya no es cierto."""
        if self._copied != self._source():
            self.feedback.clear()
            self._copied = ""
