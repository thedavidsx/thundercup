"""Un tema es un conjunto de valores. Agregar otro es agregar sus valores en `catalog.py`."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Theme:
    """Todos los colores de la interfaz. Los pares «sobre» (`on_*`) se leen sobre su fondo."""

    key: str
    name: str
    dark: bool  # el sistema lo usa para sus propios diálogos y la barra de título
    # Página y tarjetas
    background: str
    surface: str
    border: str
    hover: str
    # Texto
    text: str
    muted: str
    # Acción principal
    action: str
    action_hover: str
    on_action: str
    action_disabled: str
    on_action_disabled: str
    # Selección y avisos
    selection: str
    note: str
    on_note: str
    danger: str
    danger_background: str
    # Zona de arrastre
    drop_border: str
    drop_background: str
    # Foco y controles
    focus: str
    control_border: str
    disabled_text: str
    disabled_background: str
    track: str
    handle: str
    # Reproductor
    player: str
    on_player: str
    player_border: str
    player_hover: str
    progress: str
    wave_pending: str
    play: str
    play_hover: str
    on_play: str
    capture: str
    capture_hover: str
    capture_border: str
    capture_disabled_text: str
    # Sobre las imágenes
    badge: str
    on_badge: str
    # Ayuda emergente
    tooltip: str
    on_tooltip: str
