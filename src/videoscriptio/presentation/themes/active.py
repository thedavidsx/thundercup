"""El tema vigente. Lo que se dibuja a mano lo consulta al pintar; no guarda su propia copia."""

from __future__ import annotations

import weakref
from collections.abc import Callable

from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from videoscriptio.presentation.themes.catalog import LIGHT
from videoscriptio.presentation.themes.theme import Theme

_current: Theme = LIGHT
_followers: list[tuple[weakref.ref[QWidget], Callable[[Theme], None]]] = []


def current() -> Theme:
    return _current


def set_current(theme: Theme) -> None:
    global _current
    _current = theme
    alive = []
    for owner, apply in _followers:
        widget = owner()
        if widget is not None and isValid(widget):  # el objeto de Qt pudo destruirse antes
            apply(theme)
            alive.append((owner, apply))
    _followers[:] = alive


def follow_theme(owner: QWidget, apply: Callable[[Theme], None]) -> None:
    """Aplica `apply` con el tema vigente ahora y cada vez que cambie, mientras `owner` viva."""
    apply(_current)
    _followers.append((weakref.ref(owner), apply))
