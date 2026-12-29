"""Los temas de la aplicación. Es el único lugar de `presentation` donde se escriben colores."""

from __future__ import annotations

from videoscriptio.presentation.themes.theme import Theme

SYSTEM = "system"
DEFAULT = "light"

LIGHT = Theme(
    key="light", name="Claro", dark=False,
    background="#F4F6F7", surface="#FFFFFF", border="#DBE2E5", hover="#F5F7F7",
    text="#172B37", muted="#596B76",
    action="#1D4ED8", action_hover="#1E40AF", on_action="#FFFFFF",
    action_disabled="#C5D0EE", on_action_disabled="#3B4A6E",
    selection="#E6F0FF", note="#EFF6FF", on_note="#1E40AF",
    danger="#B42318", danger_background="#FEF3F2",
    drop_border="#93B6ED", drop_background="#F6F9FF",
    focus="#B45309", control_border="#6B7C86",
    disabled_text="#6B7C86", disabled_background="#F0F3F4", track="#E9EDEF", handle="#B7C3C9",
    player="#0F172A", on_player="#FFFFFF", player_border="#0F172A", player_hover="#22414E",
    progress="#93C5FD", wave_pending="#516779", play="#FDE047", play_hover="#FCD34D",
    on_play="#0F172A",
    capture="#26304A", capture_hover="#3A4560", capture_border="#475069",
    capture_disabled_text="#9AA5B1",
    badge="#071B28", on_badge="#FFFFFF",
    tooltip="#0F172A", on_tooltip="#FFFFFF",
)  # fmt: skip

DARK = Theme(
    key="dark", name="Oscuro", dark=True,
    background="#14181C", surface="#1D2328", border="#2D363D", hover="#242B31",
    text="#E8ECEF", muted="#A5B1BA",
    action="#6EA8FE", action_hover="#9CC4FF", on_action="#0B1424",
    action_disabled="#2C3A52", on_action_disabled="#9FB0C9",
    selection="#22344D", note="#1B2B44", on_note="#9CC4FF",
    danger="#FF9B93", danger_background="#3A1D1B",
    drop_border="#3E5F8F", drop_background="#182029",
    focus="#FFB84D", control_border="#8A98A3",
    disabled_text="#7F8C95", disabled_background="#252C32", track="#2A3239", handle="#4A5660",
    player="#0B0E12", on_player="#F2F5F7", player_border="#0B0E12", player_hover="#26323C",
    progress="#7DB4FF", wave_pending="#5A6B79", play="#FDE047", play_hover="#FDE68A",
    on_play="#0B0E12",
    capture="#2A3550", capture_hover="#3A4766", capture_border="#4C5A7C",
    capture_disabled_text="#9AA5B1",
    badge="#000000", on_badge="#FFFFFF",
    tooltip="#2A3239", on_tooltip="#E8ECEF",
)  # fmt: skip

MIDNIGHT = Theme(
    key="midnight", name="Azul noche", dark=True,
    background="#0A1426", surface="#10213C", border="#24406B", hover="#152A4A",
    text="#E6EEFA", muted="#9DB2D1",
    action="#5FB0FF", action_hover="#8FCAFF", on_action="#06101F",
    action_disabled="#1E3256", on_action_disabled="#9DB2D1",
    selection="#183B6B", note="#12305A", on_note="#9AD0FF",
    danger="#FF9A8F", danger_background="#3A1A22",
    drop_border="#3A65A5", drop_background="#0D1C34",
    focus="#FFC857", control_border="#7C93B8",
    disabled_text="#7F94B5", disabled_background="#15294A", track="#1B3157", handle="#3D5A8A",
    player="#050B17", on_player="#F0F6FF", player_border="#1F3B66", player_hover="#1E3B66",
    progress="#6FB7FF", wave_pending="#5C7399", play="#FFD84D", play_hover="#FFE680",
    on_play="#050B17",
    capture="#1B3A6B", capture_hover="#27508F", capture_border="#3A65A5",
    capture_disabled_text="#A5B8D6",
    badge="#000814", on_badge="#FFFFFF",
    tooltip="#1B3157", on_tooltip="#E6EEFA",
)  # fmt: skip

CONTRAST = Theme(
    key="contrast", name="Alto contraste", dark=True,
    background="#000000", surface="#000000", border="#FFFFFF", hover="#262626",
    text="#FFFFFF", muted="#D9D9D9",
    action="#4DC3FF", action_hover="#9BE0FF", on_action="#000000",
    action_disabled="#1A1A1A", on_action_disabled="#A0A0A0",
    selection="#002A52", note="#00264D", on_note="#FFFFFF",
    danger="#FF8A80", danger_background="#2B0000",
    drop_border="#4DC3FF", drop_background="#000000",
    focus="#FFD400", control_border="#FFFFFF",
    disabled_text="#A0A0A0", disabled_background="#1A1A1A", track="#333333", handle="#B3B3B3",
    player="#000000", on_player="#FFFFFF", player_border="#FFFFFF", player_hover="#333333",
    progress="#4DC3FF", wave_pending="#9A9A9A", play="#FFD400", play_hover="#FFE866",
    on_play="#000000",
    capture="#000000", capture_hover="#333333", capture_border="#FFFFFF",
    capture_disabled_text="#A0A0A0",
    badge="#000000", on_badge="#FFFFFF",
    tooltip="#000000", on_tooltip="#FFFFFF",
)  # fmt: skip

THEMES: dict[str, Theme] = {theme.key: theme for theme in (LIGHT, DARK, MIDNIGHT, CONTRAST)}
SYSTEM_NAME = "Según el sistema"
# El orden de la lista: primero seguir al sistema.
CHOICES: tuple[tuple[str, str], ...] = (
    (SYSTEM, SYSTEM_NAME),
    *((theme.key, theme.name) for theme in THEMES.values()),
)
