"""Lee el número de cuadro que `scenes_video` dibuja en la franja inferior."""

from __future__ import annotations

from PySide6.QtGui import QImage


def frame_number(png: bytes) -> int:
    image = QImage.fromData(png)
    row = image.height() - 12
    return sum(
        1 << bit for bit in range(16) if image.pixelColor(bit * 20 + 10, row).lightness() > 128
    )
