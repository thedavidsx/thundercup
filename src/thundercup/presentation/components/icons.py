"""Trazos del prototipo, dibujados en vectorial para cualquier escala."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

PATHS = {
    "camera": "M3 7h4l2-3h6l2 3h4v13H3z M16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0",
    "export": "M12 3v12m-5-5 5 5 5-5M4 15v6h16v-6",
    "import": "M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6",
    "edit": "M4 16 17 3l4 4-13 13-5 1zM14 6l4 4",
    "next": "M4 12h16m-7-7 7 7-7 7",
    "play": "M7 4v16l13-8Z",
    "pause": "M8 5v14M16 5v14",
    "theme": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18ZM12 3v18M12 7h4M12 11h5M12 15h4",
}


def pixmap(name: str, color: str, size: int, ratio: float = 2.0) -> QPixmap:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round">'
        f'<path d="{PATHS[name]}"/></svg>'
    )
    image = QPixmap(QSize(round(size * ratio), round(size * ratio)))
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    renderer.render(painter, QRectF(0, 0, image.width(), image.height()))
    painter.end()
    image.setDevicePixelRatio(ratio)
    return image


def icon(name: str, color: str) -> QIcon:
    return QIcon(pixmap(name, color, 18))
