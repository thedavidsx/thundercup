"""Tema de la aplicación: cuál se muestra, cuál se eligió y cuál se recuerda.

Elegir tiene dos pasos: `preview` muestra un tema sin guardarlo y `commit` lo deja; `cancel` vuelve
al elegido. Cambiar de tema solo cambia colores: no toca ninguna ventana, el video ni un proceso.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from videoscriptio.application.ports.storage import ThemeMemory
from videoscriptio.presentation.themes.catalog import CHOICES, DEFAULT, SYSTEM, THEMES
from videoscriptio.presentation.themes.theme import Theme

Apply = Callable[[Theme, bool], None]


class ThemeViewModel(QObject):
    changed = Signal()

    def __init__(
        self, memory: ThemeMemory, apply: Apply, system_is_dark: Callable[[], bool]
    ) -> None:
        super().__init__()
        self._memory = memory
        self._apply = apply
        self._system_is_dark = system_is_dark
        self._choice = DEFAULT  # lo elegido y recordado
        self._shown = DEFAULT  # lo que se ve: distinto de lo elegido solo mientras se recorre
        self._theme: Theme | None = None
        self._follows = False

    @property
    def options(self) -> tuple[tuple[str, str], ...]:
        return CHOICES

    @property
    def choice(self) -> str:
        return self._choice

    @property
    def shown(self) -> str:
        return self._shown

    @property
    def theme(self) -> Theme:
        if self._theme is None:
            raise RuntimeError("Falta llamar a restore() antes de pedir el tema.")
        return self._theme

    @property
    def summary(self) -> str:
        """Lo elegido y, si sigue al sistema, el tema que resultó."""
        name = dict(CHOICES)[self._choice]
        if self._choice == SYSTEM and self._theme is not None and self._shown == SYSTEM:
            return f"{name} ({self._theme.name})"
        return name

    def restore(self) -> None:
        """Parte de lo recordado. Un valor desconocido o dañado cae al tema por defecto."""
        remembered = self._memory.recall()
        self._choice = remembered if remembered in dict(CHOICES) else DEFAULT
        self._show(self._choice)

    def preview(self, key: str) -> None:
        if key in dict(CHOICES):
            self._show(key)

    def commit(self, key: str) -> None:
        if key not in dict(CHOICES):
            return
        self._choice = key
        self._memory.remember(key)
        self._show(key)

    def cancel(self) -> None:
        self._show(self._choice)

    def system_changed(self) -> None:
        """Windows cambió de modo: solo importa si el tema que se ve sigue al sistema."""
        if self._shown == SYSTEM:
            self._show(SYSTEM)

    def _resolve(self, key: str) -> Theme:
        if key == SYSTEM:
            return THEMES["dark" if self._system_is_dark() else "light"]
        return THEMES[key]

    def _show(self, key: str) -> None:
        theme, follows = self._resolve(key), key == SYSTEM
        shown_changed = key != self._shown or self._theme is None
        # Pasar de «Claro» a «Según el sistema» no cambia colores, pero sí suelta el esquema fijado:
        # sin soltarlo Qt no avisaría cuando Windows cambie.
        if theme != self._theme or follows != self._follows:
            self._apply(theme, follows)
            self._theme, self._follows = theme, follows
            shown_changed = True
        self._shown = key
        if shown_changed:
            self.changed.emit()
