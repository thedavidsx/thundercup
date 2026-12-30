"""Cuadro final de «Reintentar»: las correcciones cuya frase cambió al transcribir de nuevo.

Se cierra solo si la persona quiere, y hasta entonces se pueden copiar. Todo lo que sale de aquí
al portapapeles, con el botón o con Ctrl+C, lleva las marcas de «Copiar para una IA».
"""

from __future__ import annotations

from PySide6.QtCore import QMimeData
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QDialog, QHBoxLayout, QPlainTextEdit, QVBoxLayout, QWidget

from videoscriptio.presentation.components.copy_for_ai import private_text
from videoscriptio.presentation.components.widgets import button, label
from videoscriptio.presentation.themes import tokens

_SIZE = (620, 400)  # cabe en la ventana más chica que se revisa (911 × 512)


class _Listing(QPlainTextEdit):
    """Texto de solo lectura y sin formato: lo corregido se muestra tal cual."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self.setPlainText(text)
        self.setReadOnly(True)
        self.setTabChangesFocus(True)
        self.setAccessibleName("Correcciones que no se conservaron")

    def createMimeDataFromSelection(self) -> QMimeData:
        return private_text(self.textCursor().selection().toPlainText())


class LostCorrections(QDialog):
    def __init__(self, count: int, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = text
        self.setWindowTitle("VideoScriptio")
        self.heading = label(
            "1 corrección no se pudo conservar"
            if count == 1
            else f"{count} correcciones no se pudieron conservar",
            "section",
            wrap=True,
        )
        explanation = label(
            "Al transcribir de nuevo, esas frases cambiaron. Copia lo que necesites antes de "
            "cerrar este cuadro: después no se puede recuperar.",
            "muted",
            wrap=True,
        )
        self.listing = _Listing(text)
        self.feedback = label("", "meta")
        self.copy = button("Copiar", "primary")
        self.copy.setDefault(True)
        self.copy.setToolTip(
            "Copia estas correcciones. Le pide a Windows que no las guarde en el historial del "
            "portapapeles (Win+V) ni las sincronice."
        )
        self.copy.clicked.connect(self.copy_now)
        self.close_button = button("Cerrar")
        self.close_button.clicked.connect(self.reject)

        actions = QHBoxLayout()
        actions.setSpacing(12)
        actions.addWidget(self.feedback, 1)
        actions.addWidget(self.copy)
        actions.addWidget(self.close_button)
        layout = QVBoxLayout(self)
        margin = tokens.CARD_PADDING
        layout.setContentsMargins(margin, margin, margin, margin)
        layout.setSpacing(12)
        layout.addWidget(self.heading)
        layout.addWidget(explanation)
        layout.addWidget(self.listing, 1)
        layout.addLayout(actions)
        self.resize(*_SIZE)
        self.copy.setFocus()

    def copy_now(self) -> None:
        clipboard = QGuiApplication.clipboard()
        if clipboard is None:
            self.feedback.setText("No se pudo acceder al portapapeles.")
            return
        clipboard.setMimeData(private_text(self._text))
        self.feedback.setText("Copiado. Pégalo donde quieras.")
