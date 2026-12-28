"""Filas de opciones como en la referencia 02: casilla o etiqueta a la izquierda y control."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QVBoxLayout, QWidget

from videoscriptio.presentation.components.widgets import label, line
from videoscriptio.presentation.themes import tokens
from videoscriptio.presentation.themes.active import current

BOX = 18


def paint_check(painter: QPainter, box: QRectF, checked: bool, enabled: bool) -> None:
    """Casilla con marca: se distingue por forma además del color."""
    c = current()
    fill = c.action if checked else c.surface
    border = c.action if checked else c.control_border
    painter.setPen(QPen(QColor(border if enabled else c.disabled_text), 1))
    painter.setBrush(QColor(fill if enabled else c.disabled_background))
    painter.drawRoundedRect(box, 3, 3)
    if checked:
        pen = QPen(QColor(c.on_action if enabled else c.disabled_text), 2.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        x, y, s = box.x(), box.y(), box.width()
        painter.drawLine(round(x + s * 0.24), round(y + s * 0.53), round(x + s * 0.42),
                         round(y + s * 0.72))  # fmt: skip
        painter.drawLine(round(x + s * 0.42), round(y + s * 0.72), round(x + s * 0.77),
                         round(y + s * 0.30))  # fmt: skip


class CheckBox(QCheckBox):
    def __init__(self, text: str, *, strong: bool = False) -> None:
        super().__init__(text)
        self._strong = strong
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _text_font(self) -> QFont:
        font = QFont(self.font())
        font.setPixelSize(tokens.BODY_PX)
        font.setWeight(QFont.Weight.Bold if self._strong else QFont.Weight.Normal)
        return font

    def sizeHint(self) -> QSize:
        from PySide6.QtGui import QFontMetrics

        width = QFontMetrics(self._text_font()).horizontalAdvance(self.text())
        return QSize(4 + BOX + 17 + width + 4, 30)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def hitButton(self, _pos: object) -> bool:
        return True

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(4.5, (self.height() - BOX) / 2, BOX, BOX)
        paint_check(painter, box, self.isChecked(), self.isEnabled())
        if self.hasFocus():
            painter.setPen(QPen(QColor(current().focus), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(box.adjusted(-3, -3, 3, 3), 5, 5)
        painter.setFont(self._text_font())
        painter.setPen(QColor(current().text if self.isEnabled() else current().disabled_text))
        area = self.rect().adjusted(4 + BOX + 17, 0, 0, 0)
        painter.drawText(area, Qt.AlignmentFlag.AlignVCenter, self.text())


class ComboBox(QComboBox):
    """La rueda no cambia el valor al desplazar la página."""

    def __init__(self, name: str, items: Sequence[tuple[str, object]]) -> None:
        super().__init__()
        self.setAccessibleName(name)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        for text, data in items:
            self.addItem(text, data)
        self.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Wheel:
            event.ignore()
            return True
        return super().eventFilter(watched, event)

    def select(self, data: object) -> None:
        index = next((i for i in range(self.count()) if self.itemData(i) == data), -1)
        self.setCurrentIndex(index)

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        # La flecha se dibuja aquí, no con una imagen: así toma el color del tema.
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = current()
        pen = QPen(QColor(c.text if self.isEnabled() else c.disabled_text), 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        x, y = self.width() - 14.0, self.height() / 2
        painter.drawPolyline(
            [QPointF(x - 3.5, y - 1.5), QPointF(x, y + 2), QPointF(x + 3.5, y - 1.5)]
        )


class OptionRow(QWidget):
    """Fila de 78 px (58 si es solo una casilla) con línea inferior."""

    def __init__(self, left: QWidget | str, *controls: QWidget, last: bool = False) -> None:
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        row = QHBoxLayout()
        row.setSpacing(14)
        row.setContentsMargins(0, 14, 0, 14)
        if isinstance(left, str):
            text = label(left)
            if controls:
                text.setBuddy(controls[0])
            left = text
        row.addWidget(left)
        row.addStretch(1)
        for control in controls:
            row.addWidget(control)
        outer.addLayout(row)
        if not last:
            outer.addWidget(line())

    def mousePressEvent(self, event: QMouseEvent) -> None:
        event.ignore()
