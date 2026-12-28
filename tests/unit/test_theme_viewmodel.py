"""Elegir tema: ver sin guardar, dejar, volver, seguir al sistema y recordar con datos dañados."""

from __future__ import annotations

import pytest

from videoscriptio.infrastructure.filesystem.preferences import JsonPreferences, RememberedTheme
from videoscriptio.presentation.themes.catalog import CONTRAST, DARK, LIGHT, MIDNIGHT, SYSTEM
from videoscriptio.presentation.viewmodels.theme import ThemeViewModel


class Memory:
    def __init__(self, value: str = "") -> None:
        self.value = value
        self.saved: list[str] = []

    def recall(self) -> str:
        return self.value

    def remember(self, value: str) -> None:
        self.value = value
        self.saved.append(value)


class Screen:
    """Reemplaza a la aplicación: anota qué tema se aplicó y si seguía al sistema."""

    def __init__(self) -> None:
        self.applied: list[tuple[str, bool]] = []
        self.system_dark = False

    def apply(self, theme, follows_system: bool) -> None:
        self.applied.append((theme.key, follows_system))

    def is_dark(self) -> bool:
        return self.system_dark


def make(value: str = "") -> tuple[ThemeViewModel, Memory, Screen]:
    memory, screen = Memory(value), Screen()
    themes = ThemeViewModel(memory, screen.apply, screen.is_dark)
    themes.restore()
    return themes, memory, screen


def test_without_a_choice_it_starts_in_light_like_before():
    themes, memory, screen = make()
    assert themes.theme is LIGHT
    assert themes.choice == themes.shown == "light"
    assert screen.applied == [("light", False)]
    assert memory.saved == []


@pytest.mark.parametrize(
    ("key", "theme"), [("dark", DARK), ("midnight", MIDNIGHT), ("contrast", CONTRAST)]
)
def test_the_remembered_theme_comes_back(key, theme):
    themes, _memory, screen = make(key)
    assert themes.theme is theme
    assert screen.applied == [(key, False)]


@pytest.mark.parametrize("damaged", ["", "rosa", "Dark", "dark\n", "../../x", "x" * 500, "system "])
def test_a_damaged_value_falls_back_to_light(damaged):
    themes, _memory, _screen = make(damaged)
    assert themes.theme is LIGHT
    assert themes.choice == "light"


def test_a_damaged_preferences_file_falls_back_to_light(tmp_path):
    path = tmp_path / "preferencias.json"
    for content in ("{no es json", '["dark"]', '{"theme": 7}', '{"theme": "' + "z" * 200 + '"}'):
        path.write_text(content, "utf8")
        memory = RememberedTheme(JsonPreferences(path))
        screen = Screen()
        themes = ThemeViewModel(memory, screen.apply, screen.is_dark)
        themes.restore()
        assert themes.theme is LIGHT, content


def test_the_choice_survives_a_new_session_through_the_preferences_file(tmp_path):
    path = tmp_path / "preferencias.json"
    first = ThemeViewModel(RememberedTheme(JsonPreferences(path)), Screen().apply, lambda: False)
    first.restore()
    first.commit("midnight")
    second = ThemeViewModel(RememberedTheme(JsonPreferences(path)), Screen().apply, lambda: False)
    second.restore()
    assert second.choice == "midnight"
    assert second.theme is MIDNIGHT


def test_previewing_shows_the_theme_without_saving_it():
    themes, memory, screen = make("dark")
    themes.preview("contrast")
    assert themes.theme is CONTRAST
    assert themes.shown == "contrast"
    assert themes.choice == "dark"
    assert memory.saved == []
    assert screen.applied[-1] == ("contrast", False)


def test_cancel_goes_back_to_the_chosen_theme():
    themes, memory, _screen = make("dark")
    themes.preview("midnight")
    themes.preview("contrast")
    themes.cancel()
    assert themes.theme is DARK
    assert themes.shown == "dark"
    assert memory.saved == []


def test_commit_keeps_the_theme_and_remembers_it():
    themes, memory, _screen = make()
    themes.preview("dark")
    themes.commit("dark")
    themes.cancel()  # cerrar la lista después de elegir no deshace nada
    assert themes.theme is DARK
    assert themes.choice == "dark"
    assert memory.saved == ["dark"]


def test_an_unknown_key_changes_nothing():
    themes, memory, screen = make("dark")
    before = list(screen.applied)
    themes.preview("rosa")
    themes.commit("rosa")
    assert themes.theme is DARK
    assert screen.applied == before
    assert memory.saved == []


def test_following_the_system_picks_light_or_dark_and_follows_windows():
    themes, memory, screen = make()
    screen.system_dark = True
    themes.commit(SYSTEM)
    assert themes.theme is DARK
    assert screen.applied[-1] == ("dark", True)
    assert memory.value == SYSTEM
    screen.system_dark = False
    themes.system_changed()
    assert themes.theme is LIGHT
    assert themes.choice == SYSTEM


def test_a_system_change_is_ignored_when_the_theme_is_not_the_systems():
    themes, _memory, screen = make("midnight")
    before = list(screen.applied)
    screen.system_dark = True
    themes.system_changed()
    assert themes.theme is MIDNIGHT
    assert screen.applied == before


def test_a_system_change_that_gives_the_same_theme_does_not_repaint():
    themes, _memory, screen = make(SYSTEM)
    screen.applied.clear()
    themes.system_changed()
    assert screen.applied == []


def test_switching_from_light_to_system_releases_the_fixed_scheme_even_if_the_colors_match():
    themes, _memory, screen = make("light")
    screen.system_dark = False
    themes.commit(SYSTEM)
    assert screen.applied[-1] == ("light", True)


def test_the_summary_names_the_system_result():
    themes, _memory, screen = make(SYSTEM)
    screen.system_dark = True
    themes.system_changed()
    assert themes.summary == "Según el sistema (Oscuro)"
    themes.commit("midnight")
    assert themes.summary == "Azul noche"


def test_changes_are_announced_only_when_something_changes():
    themes, _memory, _screen = make("dark")
    heard: list[str] = []
    themes.changed.connect(lambda: heard.append(themes.shown))
    themes.preview("dark")
    themes.preview("midnight")
    themes.cancel()
    assert heard == ["midnight", "dark"]
