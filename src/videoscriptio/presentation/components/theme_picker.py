"""Lista de temas del botón de la cabecera.

Recorrerla con el teclado o el puntero muestra el tema al instante. Entrar o un clic lo deja;
Escape, o cerrar sin elegir, vuelve al anterior.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QTimer
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QMenu, QPushButton, QWidget

from videoscriptio.presentation.viewmodels.theme import ThemeViewModel


class ThemePicker:
    def __init__(self, themes: ThemeViewModel, anchor: QPushButton, window: QWidget) -> None:
        self._themes = themes
        self._anchor = anchor
        self._window = window
        self.menu: QMenu | None = None
        self._chosen = False
        anchor.clicked.connect(self.open)
        themes.changed.connect(self._refresh)
        self._refresh()

    def _refresh(self) -> None:
        summary = self._themes.summary
        self._anchor.setAccessibleName(f"Tema: {summary}")
        self._anchor.setAccessibleDescription("Abre la lista de temas. Atajo: Ctrl+K")

    def open(self) -> None:
        if self.menu is not None:  # ya abierta
            return
        menu = QMenu(self._window)
        menu.setAccessibleName("Temas")
        group = QActionGroup(menu)
        current: QAction | None = None
        for key, name in self._themes.options:
            action = menu.addAction(name)
            action.setData(key)
            action.setCheckable(True)
            group.addAction(action)
            if key == self._themes.choice:
                action.setChecked(True)
                current = action
        menu.hovered.connect(self._preview)
        menu.triggered.connect(self._commit)
        # Cerrar sin elegir (Escape, clic fuera): `triggered` llega antes del siguiente ciclo.
        menu.aboutToHide.connect(lambda: QTimer.singleShot(0, lambda: self._finish(menu)))
        self.menu = menu
        self._chosen = False
        menu.popup(self._anchor.mapToGlobal(QPoint(0, self._anchor.height())))
        if current is not None:
            menu.setActiveAction(current)

    def _preview(self, action: QAction) -> None:
        self._themes.preview(str(action.data()))

    def _commit(self, action: QAction) -> None:
        self._chosen = True
        self._themes.commit(str(action.data()))

    def _finish(self, menu: QMenu) -> None:
        if menu is not self.menu:  # otra lista ya tomó su lugar
            return
        self.menu = None
        if not self._chosen:
            self._themes.cancel()
        menu.deleteLater()
