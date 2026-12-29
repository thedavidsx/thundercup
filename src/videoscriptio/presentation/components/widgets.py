"""Piezas pequeñas compartidas por las vistas."""

from __future__ import annotations

from typing import Literal

from PySide6.QtCore import QMimeData, QSize, Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from videoscriptio.presentation.components.icons import icon, pixmap
from videoscriptio.presentation.themes import tokens
from videoscriptio.presentation.themes.active import follow_theme

Role = Literal["title", "section", "strong", "muted", "meta", "note", "error", "body", "dot"]


def label(text: str, role: Role = "body", *, wrap: bool = False) -> QLabel:
    widget = QLabel(text)
    # Los nombres de archivo y el texto reconocido no se interpretan como HTML.
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setProperty("role", role)
    widget.setWordWrap(wrap)
    return widget


def button(
    text: str,
    variant: Literal["normal", "primary", "flat"] = "normal",
    icon_name: str | None = None,
    *,
    icon_after: bool = False,
) -> QPushButton:
    widget = QPushButton(text)
    widget.setProperty("variant", variant)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon_name:
        follow_theme(
            widget,
            lambda c: widget.setIcon(
                icon(icon_name, c.on_action if variant == "primary" else c.text)
            ),
        )
        widget.setIconSize(QSize(18, 18))
        if icon_after:
            widget.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    return widget


def line() -> QFrame:
    widget = QFrame()
    widget.setProperty("line", True)
    return widget


class Card(QFrame):
    def __init__(self, padding: int = tokens.CARD_PADDING, spacing: int = 0) -> None:
        super().__init__()
        self.setProperty("card", True)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(padding, padding, padding, padding)
        self.body.setSpacing(spacing)


class Page(QScrollArea):
    """Etapa con contenido centrado, ancho máximo y desplazamiento si la ventana es chica."""

    def __init__(self, max_width: int, top: int) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host = QWidget()
        host.setObjectName("page")
        outer = QHBoxLayout(host)
        outer.setContentsMargins(24, top, 24, 24)
        column = QWidget()
        column.setMaximumWidth(max_width)
        column.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        outer.addStretch(0)
        outer.addWidget(column, 1000)
        outer.addStretch(0)
        self.column = QVBoxLayout(column)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(tokens.GAP)
        self.setWidget(host)


def dropped_source(data: QMimeData) -> str | None:
    """Texto que llegó por arrastre. Un solo elemento; la validación decide si sirve."""
    urls = data.urls()
    if len(urls) != 1:
        return None
    return urls[0].toLocalFile() if urls[0].isLocalFile() else urls[0].toString()


class DropZone(QFrame):
    source_dropped = Signal(str)
    choose_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("dropZone")
        self.setAcceptDrops(True)
        self.setMinimumHeight(348)
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(15)
        picture = QLabel()
        follow_theme(picture, lambda c: picture.setPixmap(pixmap("import", c.action, 44)))
        self.choose = button("Elegir video", "primary")
        self.choose.setAccessibleDescription("Abre el selector de archivos")
        self.choose.clicked.connect(self.choose_requested)
        for widget in (
            picture,
            label("Arrastra un video hasta aquí", "section"),
            label("MP4, MOV, MKV o WebM", "muted"),
            self.choose,
        ):
            layout.addWidget(widget, alignment=Qt.AlignmentFlag.AlignHCenter)

    def _set_active(self, active: bool) -> None:
        self.setProperty("active", active)
        self.style().polish(self)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            self._set_active(True)
            event.acceptProposedAction()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self._set_active(False)

    def dropEvent(self, event: QDropEvent) -> None:
        self._set_active(False)
        # Varios archivos a la vez: cadena vacía, que el ViewModel explica.
        self.source_dropped.emit(dropped_source(event.mimeData()) or "")
        event.acceptProposedAction()


def elide(widget: QLabel, text: str) -> str:
    """Nombres muy largos: se recorta el centro y el completo queda en la descripción."""
    width = max(200, widget.width())
    return widget.fontMetrics().elidedText(text, Qt.TextElideMode.ElideMiddle, width)
