"""Los valores de cada tema: que existan, que se lean y que lo marcado no dependa del color."""

from __future__ import annotations

import dataclasses
import re

import pytest

from tests.support.contrast import DISABLED, GRAPHIC, TEXT, TEXT_HIGH, contrast
from videoscriptio.presentation.themes.catalog import CHOICES, CONTRAST, DEFAULT, SYSTEM, THEMES
from videoscriptio.presentation.themes.theme import Theme

ALL = list(THEMES.values())


def minimum(theme: Theme) -> float:
    return TEXT_HIGH if theme is CONTRAST else TEXT


# (primer plano, fondo) de cada texto que la interfaz dibuja sobre un fondo propio.
TEXT_PAIRS = [
    ("text", "background"), ("text", "surface"), ("text", "hover"), ("text", "selection"),
    ("text", "drop_background"), ("text", "note"),
    ("muted", "background"), ("muted", "surface"), ("muted", "hover"),
    ("action", "background"), ("action", "surface"), ("action", "selection"),
    ("action", "hover"), ("action", "note"), ("action", "drop_background"),
    ("on_action", "action"), ("on_action", "action_hover"),
    ("on_note", "note"), ("danger", "danger_background"),
    ("on_player", "player"), ("on_player", "player_hover"), ("on_player", "capture"),
    ("on_player", "capture_hover"), ("on_play", "play"), ("on_play", "play_hover"),
    ("on_badge", "badge"), ("on_tooltip", "tooltip"),
]  # fmt: skip
# Deshabilitado: la norma no lo exige, pero debe seguir leyéndose.
DISABLED_PAIRS = [
    ("disabled_text", "surface"), ("disabled_text", "background"),
    ("disabled_text", "disabled_background"), ("on_action_disabled", "action_disabled"),
    ("capture_disabled_text", "capture"), ("capture_disabled_text", "player"),
]  # fmt: skip
# Marcas que no son texto: foco, selección, bordes de control, onda. El borde punteado de la zona
# de arrastre no entra: es decorativo, la zona se reconoce por su texto y su botón.
GRAPHIC_PAIRS = [
    ("focus", "background"), ("focus", "surface"), ("focus", "player"), ("focus", "selection"),
    ("focus", "hover"), ("control_border", "surface"), ("action", "surface"),
    ("action", "selection"), ("progress", "player"), ("wave_pending", "player"),
    ("on_player", "player"),
]  # fmt: skip


def value(theme: Theme, field: str) -> str:
    result = getattr(theme, field)
    assert isinstance(result, str)
    return result


def test_there_are_the_five_choices_in_order():
    assert [name for _key, name in CHOICES] == [
        "Según el sistema", "Claro", "Oscuro", "Azul noche", "Alto contraste",
    ]  # fmt: skip
    assert CHOICES[0][0] == SYSTEM
    assert DEFAULT == "light"


@pytest.mark.parametrize("theme", ALL, ids=lambda theme: theme.key)
def test_every_theme_defines_all_its_colors(theme):
    for field in dataclasses.fields(Theme):
        if field.name in {"key", "name", "dark"}:
            continue
        assert re.fullmatch(r"#[0-9A-Fa-f]{6}", value(theme, field.name)), field.name


@pytest.mark.parametrize("theme", ALL, ids=lambda theme: theme.key)
def test_texts_meet_the_contrast_of_their_theme(theme):
    failures = {
        (fg, bg): round(contrast(value(theme, fg), value(theme, bg)), 2)
        for fg, bg in TEXT_PAIRS
        if contrast(value(theme, fg), value(theme, bg)) < minimum(theme)
    }
    assert not failures, failures


@pytest.mark.parametrize("theme", ALL, ids=lambda theme: theme.key)
def test_disabled_texts_keep_three_to_one(theme):
    failures = {
        (fg, bg): round(contrast(value(theme, fg), value(theme, bg)), 2)
        for fg, bg in DISABLED_PAIRS
        if contrast(value(theme, fg), value(theme, bg)) < DISABLED
    }
    assert not failures, failures


@pytest.mark.parametrize("theme", ALL, ids=lambda theme: theme.key)
def test_focus_selection_and_controls_stand_out_without_depending_on_hue(theme):
    failures = {
        (fg, bg): round(contrast(value(theme, fg), value(theme, bg)), 2)
        for fg, bg in GRAPHIC_PAIRS
        if contrast(value(theme, fg), value(theme, bg)) < GRAPHIC
    }
    assert not failures, failures


def test_the_failure_is_detected_when_a_pair_loses_contrast():
    weak = dataclasses.replace(THEMES["light"], muted="#C8D0D4")
    assert contrast(weak.muted, weak.surface) < TEXT


def test_themes_are_distinct_in_luminance_of_their_background():
    dark = {t.key for t in ALL if t.dark}
    assert dark == {"dark", "midnight", "contrast"}
    assert THEMES["light"].dark is False
