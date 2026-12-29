from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QAbstractSlider, QSizePolicy

from videoscriptio.presentation.themes.active import current


class Timeline(QAbstractSlider):
    """Onda del audio real que también es control de posición.

    Sin onda disponible muestra una barra de tiempo simple. Para lectores de pantalla y teclado es
    un control deslizante normal.
    """

    def __init__(self) -> None:
        super().__init__()
        self.setOrientation(Qt.Orientation.Horizontal)
        self.setSingleStep(5000)
        self.setPageStep(30_000)
        self.setFixedHeight(48)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Posición en el video")
        self._peaks: tuple[float, ...] = ()

    def sizeHint(self) -> QSize:
        return QSize(300, 48)

    def set_peaks(self, peaks: tuple[float, ...]) -> None:
        self._peaks = peaks
        self.update()

    def show_position(self, position_ms: int) -> None:
        """Mueve el control sin avisar: el cambio viene del reproductor."""
        if not self.isSliderDown():
            blocked = self.blockSignals(True)
            self.setValue(position_ms)
            self.blockSignals(blocked)
            self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        theme = current()
        fraction = self.value() / max(1, self.maximum())
        middle, width = self.height() / 2, self.width()
        if self._peaks:
            step = width / len(self._peaks)
            bar = max(1.5, step - 2)
            for index, peak in enumerate(self._peaks):
                height = 4 + peak * (self.height() - 8)
                played = (index + 0.5) / len(self._peaks) <= fraction
                painter.setBrush(QColor(theme.progress if played else theme.wave_pending))
                painter.drawRoundedRect(
                    QRectF(index * step, middle - height / 2, bar, height), 1.5, 1.5
                )
        else:
            for color, part in ((theme.wave_pending, 1.0), (theme.progress, fraction)):
                painter.setBrush(QColor(color))
                painter.drawRoundedRect(QRectF(0, middle - 3, width * part, 6), 3, 3)
        painter.setBrush(QColor(theme.on_player))
        x = min(width - 2.0, fraction * width)
        painter.drawRoundedRect(QRectF(x - 1, 2, 2, self.height() - 4), 1, 1)
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(theme.focus), 2))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 5, 5)

    def _seek(self, event: QMouseEvent) -> None:
        fraction = min(1.0, max(0.0, event.position().x() / max(1, self.width())))
        self.setValue(round(fraction * self.maximum()))
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.setSliderDown(True)
            self._seek(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self.isSliderDown():
            self._seek(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self.setSliderDown(False)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Space:
            event.ignore()  # lo atiende la página: reproducir o pausar
            return
        super().keyPressEvent(event)
