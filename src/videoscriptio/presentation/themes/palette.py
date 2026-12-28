"""Paleta de Qt y aplicación de un tema a toda la interfaz.

Sin la paleta, lo que el stylesheet no pinta (diálogos, menús, menú contextual, desplegables)
tomaría los colores del sistema: con Windows en oscuro quedaba texto oscuro sobre fondo negro.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

from videoscriptio.presentation.themes import active
from videoscriptio.presentation.themes.stylesheet import stylesheet
from videoscriptio.presentation.themes.theme import Theme


def build_palette(theme: Theme) -> QPalette:
    palette = QPalette()
    roles = {
        QPalette.ColorRole.Window: theme.background,
        QPalette.ColorRole.WindowText: theme.text,
        QPalette.ColorRole.Base: theme.surface,
        QPalette.ColorRole.AlternateBase: theme.background,
        QPalette.ColorRole.Text: theme.text,
        QPalette.ColorRole.Button: theme.surface,
        QPalette.ColorRole.ButtonText: theme.text,
        QPalette.ColorRole.BrightText: theme.on_action,
        QPalette.ColorRole.ToolTipBase: theme.tooltip,
        QPalette.ColorRole.ToolTipText: theme.on_tooltip,
        QPalette.ColorRole.PlaceholderText: theme.muted,
        QPalette.ColorRole.Highlight: theme.action,
        QPalette.ColorRole.HighlightedText: theme.on_action,
        QPalette.ColorRole.Link: theme.action,
        QPalette.ColorRole.LinkVisited: theme.action_hover,
    }
    for role, color in roles.items():
        palette.setColor(role, QColor(color))
    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(theme.disabled_text))
    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.Button, QColor(theme.disabled_background)
    )
    return palette


def system_is_dark() -> bool:
    """Lo que dice Windows. Para leerlo hay que soltar el esquema que la aplicación fijó."""
    hints = QGuiApplication.styleHints()
    hints.unsetColorScheme()
    return hints.colorScheme() == Qt.ColorScheme.Dark


def apply_theme(app: QApplication, theme: Theme, *, follows_system: bool = False) -> None:
    """Pone el tema en la paleta, el esquema de color y el stylesheet, sin tocar ninguna ventana.

    Con `follows_system` el esquema de color queda como el del sistema; si no, se fija al del tema
    para que lo que dibuja Qt (diálogos, barra de título) coincida con él.
    """
    hints = app.styleHints()
    if follows_system:
        hints.unsetColorScheme()
    else:
        hints.setColorScheme(Qt.ColorScheme.Dark if theme.dark else Qt.ColorScheme.Light)
    active.set_current(theme)
    app.setPalette(build_palette(theme))
    app.setStyleSheet(stylesheet(theme))
    # Lo dibujado a mano toma el tema al pintar: basta pedir que se repinte.
    for widget in app.allWidgets():
        widget.update()
