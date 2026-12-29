"""Botón «Copiar para una IA»: deja el texto en el portapapeles y dice qué copió.

El programa no envía nada: la persona pega donde quiera. La copia lleva las marcas con que Windows
la deja fuera del historial (Win+V) y de la sincronización entre equipos. Son un pedido: un gestor
de portapapeles de otro fabricante puede ignorarlas.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QByteArray, QMimeData
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from videoscriptio.application.exports.ai_text import AI_HEADER
from videoscriptio.presentation.components.widgets import button, label

NO_TEXT = "No hay texto para copiar."
# Formatos de Windows para el historial y la nube del portapapeles. Los tres van con un DWORD 0:
# del primero basta con que esté, y en los otros dos el 0 significa «no».
_PRIVACY_FORMATS = (
    "ExcludeClipboardContentFromMonitorProcessing",
    "CanIncludeInClipboardHistory",
    "CanUploadToCloudClipboard",
)


def private_text(text: str) -> QMimeData:
    """El texto plano de siempre, más las marcas de privacidad."""
    mime = QMimeData()
    mime.setText(text)
    for name in _PRIVACY_FORMATS:
        # Así le pide Qt a Windows un formato registrado con ese nombre exacto.
        mime.setData(f'application/x-qt-windows-mime;value="{name}"', QByteArray(bytes(4)))
    return mime


class CopyForAi(QWidget):
    """El aviso queda a la vista hasta que cambie el texto o se copie de nuevo."""

    def __init__(self, source: Callable[[], str]) -> None:
        super().__init__()
        self._source = source
        self._copied = ""
        self.copy: QPushButton = button("Copiar para una IA")
        self.copy.setToolTip(
            "Copia la transcripción en párrafos, con el tiempo al comienzo de cada uno y sin "
            "imágenes. Le pide a Windows que no la guarde en el historial del portapapeles "
            "(Win+V) ni la sincronice."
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
        clipboard.setMimeData(private_text(text))
        self._copied = text
        paragraphs = text.removeprefix(AI_HEADER).count("\n\n")  # el encabezado no cuenta
        self.feedback.setText(
            f"Copiado: {paragraphs} {'párrafo' if paragraphs == 1 else 'párrafos'}. "
            "Pégalo donde quieras."
        )

    def refresh(self) -> None:
        """Si el texto cambió desde que se copió, el aviso ya no es cierto."""
        if self._copied != self._source():
            self.feedback.clear()
            self._copied = ""
