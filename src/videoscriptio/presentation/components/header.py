from __future__ import annotations

from collections.abc import Callable
from importlib.resources import files

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPaintEvent, QPen
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import QAbstractButton, QFrame, QGridLayout, QHBoxLayout, QLabel, QWidget

from videoscriptio.presentation.components.widgets import button, label
from videoscriptio.presentation.themes import tokens
from videoscriptio.presentation.themes.active import current

STAGES = ("Importar", "Configurar", "Revisar", "Exportar")


class StepButton(QAbstractButton):
    """Número en círculo y nombre. La etapa actual cambia de relleno, no solo de color."""

    def __init__(self, number: int, text: str) -> None:
        super().__init__()
        self._number = number
        self.setText(text)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def _label_font(self) -> QFont:
        font = QFont(self.font())
        font.setPixelSize(14)
        font.setWeight(QFont.Weight.Bold)
        return font

    def sizeHint(self) -> QSize:
        width = QFontMetrics(self._label_font()).horizontalAdvance(self.text())
        return QSize(7 + 25 + 12 + width + 7, 40)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = current()
        active = self.isChecked()
        idle = c.disabled_text if not self.isEnabled() else c.muted
        if self.hasFocus():
            painter.setPen(QPen(QColor(c.focus), 2))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 8, 8)
        circle = QRectF(7.5, self.height() / 2 - 12, 24, 24)
        edge = c.control_border if self.isEnabled() else c.border
        painter.setPen(QPen(QColor(c.action if active else edge), 1))
        painter.setBrush(QColor(c.action if active else c.surface))
        painter.drawEllipse(circle)
        font = self._label_font()
        font.setPixelSize(12)
        painter.setFont(font)
        painter.setPen(QColor(c.on_action if active else idle))
        painter.drawText(circle, Qt.AlignmentFlag.AlignCenter, str(self._number))
        painter.setFont(self._label_font())
        painter.setPen(QColor(c.action if active else idle))
        painter.drawText(
            self.rect().adjusted(44, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, self.text()
        )


class Header(QFrame):
    stage_requested = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("header")
        self.setFixedHeight(tokens.HEADER_HEIGHT)
        logo = QSvgWidget()
        logo.load((files("videoscriptio.presentation.resources") / "logo.svg").read_bytes())
        logo.setFixedSize(43, 43)
        brand = QLabel("VideoScriptio")
        brand.setObjectName("brand")
        left = _row(logo, brand)
        self._steps: list[StepButton] = []
        for number, text in enumerate(STAGES, 1):
            step = StepButton(number, text)
            step.clicked.connect(self._forward(number - 1))
            self._steps.append(step)
        steps = _row(*self._steps, spacing=22)
        self._local = _row(label("●", "dot"), label("Procesamiento local", "meta"), spacing=8)
        self.theme_button = button("Tema", "flat", "theme")
        self.theme_button.setToolTip("Cambiar el tema (Ctrl+K)")
        right = _row(self._local, self.theme_button, spacing=16)
        self._grid = grid = QGridLayout(self)
        grid.setContentsMargins(tokens.PAGE_MARGIN, 0, tokens.PAGE_MARGIN, 0)
        grid.addWidget(left, 0, 0, Qt.AlignmentFlag.AlignLeft)
        grid.addWidget(steps, 0, 1, Qt.AlignmentFlag.AlignCenter)
        grid.addWidget(right, 0, 2, Qt.AlignmentFlag.AlignRight)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(2, 1)
        self.set_stage(0, {0})

    def _forward(self, index: int) -> Callable[[], None]:
        def emit() -> None:
            # El estado marcado lo decide la etapa real, no el clic.
            self._steps[index].setChecked(not self._steps[index].isChecked())
            self.stage_requested.emit(index)

        return emit

    def set_stage(self, current: int, reachable: set[int]) -> None:
        for index, step in enumerate(self._steps):
            step.setChecked(index == current)
            step.setEnabled(index in reachable or index == current)
            state = "etapa actual" if index == current else ""
            step.setAccessibleName(f"{index + 1}. {step.text()}{', ' + state if state else ''}")

    def fit(self, width: int) -> None:
        """Alinea con el contenido de la página y oculta lo accesorio si no cabe."""
        self._local.setVisible(width >= 1000)
        margin = max(24, (width - tokens.CONTENT_WIDTH) // 2)
        self._grid.setContentsMargins(margin, 0, margin, 0)


def _row(*widgets: QWidget, spacing: int = 12) -> QWidget:
    host = QWidget()
    layout = QHBoxLayout(host)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    for widget in widgets:
        layout.addWidget(widget)
    return host
