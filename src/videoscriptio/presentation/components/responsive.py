from __future__ import annotations

from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QBoxLayout, QWidget

from videoscriptio.presentation.themes import tokens


class ResponsiveRow(QWidget):
    """Dos paneles lado a lado que se apilan cuando no caben."""

    def __init__(self, left: QWidget, right: QWidget, stretch: tuple[int, int]) -> None:
        super().__init__()
        self._stack_below = 860
        self._layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(tokens.GAP)
        self._layout.addWidget(left, stretch[0])
        self._layout.addWidget(right, stretch[1])

    @property
    def stacked(self) -> bool:
        return self._layout.direction() == QBoxLayout.Direction.TopToBottom

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        stacked = event.size().width() < self._stack_below
        if stacked != self.stacked:
            self._layout.setDirection(
                QBoxLayout.Direction.TopToBottom if stacked else QBoxLayout.Direction.LeftToRight
            )
