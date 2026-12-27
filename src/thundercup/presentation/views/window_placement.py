"""Tamaño y posición de la ventana: nunca más grande que la pantalla ni fuera de ella."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from PySide6.QtCore import QRect

DEFAULT_SIZE = (1440, 960)
MINIMUM_SIZE = (720, 480)
# Lo que el sistema suma a la ventana (barra de título y bordes) y no entra en su tamaño interior.
FRAME_HEIGHT = 48
_LIMIT = 20_000  # un valor recordado mayor a esto no es de una pantalla real
_VISIBLE = 120  # px de la barra de título que deben quedar a la vista para poder arrastrarla


@dataclass(frozen=True, slots=True)
class Placement:
    """`x` e `y` son la esquina de la ventana con su marco; el tamaño es el interior."""

    x: int
    y: int
    width: int
    height: int
    maximized: bool = False

    def encode(self) -> str:
        return f"{self.x},{self.y},{self.width},{self.height},{int(self.maximized)}"

    @staticmethod
    def decode(text: str) -> Placement | None:
        """Lee lo recordado. El archivo de preferencias no es de confianza: lo raro se descarta."""
        parts = text.split(",")
        if len(parts) != 5 or not all(part.strip().lstrip("-").isdecimal() for part in parts):
            return None
        x, y, width, height, flag = (int(part) for part in parts)
        if flag not in (0, 1) or abs(x) > _LIMIT or abs(y) > _LIMIT:
            return None
        if not (MINIMUM_SIZE[0] <= width <= _LIMIT and MINIMUM_SIZE[1] <= height <= _LIMIT):
            return None
        return Placement(x, y, width, height, bool(flag))


def _on_screen(saved: Placement, area: QRect) -> bool:
    """La barra de título queda a la vista en esa pantalla: se puede agarrar y mover."""
    grip = QRect(saved.x, saved.y, saved.width, FRAME_HEIGHT).intersected(area)
    return grip.width() >= _VISIBLE and grip.height() > 0


def place(saved: Placement | None, areas: Sequence[QRect]) -> Placement:
    """Dónde y cómo abre la ventana. `areas` son las zonas útiles de cada pantalla (sin barra de
    tareas); la primera es la principal.

    Sin nada recordado abre en 1440 × 960. Si no cabe en la pantalla se ajusta al área disponible,
    centrada, y se maximiza. Con algo recordado se respeta, pero dentro de una pantalla que exista
    ahora: si ya no está o quedó fuera de vista, vuelve al centro de la principal.
    """
    anchored = next((a for a in areas if saved and _on_screen(saved, a)), None)
    area = anchored or areas[0]
    width, height = (saved.width, saved.height) if saved else DEFAULT_SIZE
    fits = width <= area.width() and height + FRAME_HEIGHT <= area.height()
    width = min(width, area.width())
    height = min(height, area.height() - FRAME_HEIGHT)
    if saved and anchored:
        x = min(max(saved.x, area.left()), area.right() - width + 1)
        y = min(max(saved.y, area.top()), area.bottom() - height - FRAME_HEIGHT + 1)
    else:
        x = area.x() + (area.width() - width) // 2
        y = area.y() + (area.height() - height - FRAME_HEIGHT) // 2
    return Placement(x, y, width, height, bool(saved and saved.maximized) or not fits)
