"""Contraste de color según WCAG 2, para medir la interfaz dibujada."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage

TEXT = 4.5
TEXT_HIGH = 7.0
DISABLED = 3.0
GRAPHIC = 3.0


def luminance(color: QColor) -> float:
    def channel(value: float) -> float:
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4

    return (
        0.2126 * channel(color.redF()) + 0.7152 * channel(color.greenF())
        + 0.0722 * channel(color.blueF())
    )  # fmt: skip


def contrast(first: QColor | str, second: QColor | str) -> float:
    high, low = sorted((luminance(QColor(first)), luminance(QColor(second))), reverse=True)
    return (high + 0.05) / (low + 0.05)


def pixels(image: QImage) -> np.ndarray:
    """Los píxeles como matriz alto × ancho × RGB."""
    image = image.convertToFormat(QImage.Format.Format_RGB32)
    raw = np.frombuffer(image.constBits(), dtype=np.uint8)
    full = raw.reshape(image.height(), image.bytesPerLine() // 4, 4)
    return full[:, : image.width(), [2, 1, 0]]


def luminances(colors: np.ndarray) -> np.ndarray:
    """Luminancia relativa de cada color (filas RGB de 0 a 255)."""
    scaled = colors / 255.0
    linear = np.where(scaled <= 0.03928, scaled / 12.92, ((scaled + 0.055) / 1.055) ** 2.4)
    return linear @ np.array([0.2126, 0.7152, 0.0722])


def measure(image: QImage, area: QRect | None = None) -> float:
    """Contraste entre el fondo (el color más frecuente) y el color más lejano a él: el texto."""
    rect = (area or image.rect()).intersected(image.rect())
    if rect.isEmpty():
        return float("inf")
    block = pixels(image)[rect.top() : rect.bottom() + 1, rect.left() : rect.right() + 1]
    colors, counts = np.unique(block.reshape(-1, 3), axis=0, return_counts=True)
    lum = luminances(colors.astype(float))
    return float(ratios(lum, lum[counts.argmax()]).max())


def ratios(first: np.ndarray, second: np.ndarray | float) -> np.ndarray:
    high, low = np.maximum(first, second), np.minimum(first, second)
    return (high + 0.05) / (low + 0.05)
