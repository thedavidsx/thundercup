from __future__ import annotations

from videoscriptio.presentation.themes import tokens as t
from videoscriptio.presentation.themes.theme import Theme


def stylesheet(c: Theme) -> str:
    return f"""
* {{ font-size: {t.BODY_PX}px; color: {c.text}; }}
QMainWindow, QScrollArea, #page {{ background: {c.background}; border: 0; }}
#header {{ background: {c.surface}; border-bottom: 1px solid {c.border}; }}
#actionBar {{ background: {c.surface}; border: 0; border-top: 1px solid {c.border}; }}
#brand {{ font-size: 25px; font-weight: 700; }}
QLabel {{ background: transparent; }}
QLabel[role="title"] {{ font-size: {t.TITLE_PX}px; font-weight: 700; }}
QLabel[role="section"] {{ font-size: {t.SECTION_PX}px; font-weight: 700; }}
QLabel[role="strong"] {{ font-weight: 700; }}
QLabel[role="muted"] {{ font-size: 14px; color: {c.muted}; }}
QLabel[role="meta"] {{ font-size: {t.META_PX}px; color: {c.muted}; }}
QLabel[role="dot"] {{ font-size: 11px; color: {c.action}; }}
QLabel[role="note"] {{ background: {c.note}; color: {c.on_note}; font-size: 14px;
    border-radius: 10px; padding: 14px; }}
QLabel[role="error"] {{ background: {c.danger_background}; color: {c.danger}; font-size: 14px;
    border: 1px solid {c.danger}; border-radius: 10px; padding: 13px; }}
QFrame[card="true"] {{ background: {c.surface}; border: 1px solid {c.border};
    border-radius: {t.RADIUS_CARD}px; }}
QFrame[line="true"] {{ background: {c.border}; border: 0; max-height: 1px; min-height: 1px; }}
QPushButton {{ background: {c.surface}; border: 1px solid {c.border};
    border-radius: {t.RADIUS_CONTROL}px; padding: 0 16px; min-height: {t.BUTTON_HEIGHT - 2}px;
    font-weight: 600; }}
QPushButton:hover {{ background: {c.note}; border-color: {c.progress}; }}
QPushButton:focus, QComboBox:focus, QSpinBox:focus, QLineEdit:focus {{
    border: 2px solid {c.focus}; }}
QPushButton:disabled {{ color: {c.disabled_text}; background: {c.disabled_background}; }}
QPushButton[variant="primary"] {{ background: {c.action}; color: {c.on_action};
    border-color: {c.action}; }}
QPushButton[variant="primary"]:hover {{ background: {c.action_hover}; }}
QPushButton[variant="primary"]:focus {{ border: 2px solid {c.focus}; }}
QPushButton[variant="primary"]:disabled {{ background: {c.action_disabled};
    color: {c.on_action_disabled}; border-color: {c.action_disabled}; }}
QPushButton[variant="flat"] {{ background: transparent; border: 2px solid transparent;
    color: {c.action}; font-size: 14px; padding: 0 7px; min-height: 30px; }}
QPushButton[variant="flat"]:hover {{ background: {c.note}; }}
QPushButton[variant="flat"]:focus {{ border: 2px solid {c.focus}; }}
QPushButton[variant="flat"]:disabled {{ background: transparent; color: {c.disabled_text}; }}
#dropZone {{ background: {c.drop_background}; border: 2px dashed {c.drop_border};
    border-radius: 14px; }}
#dropZone[active="true"] {{ background: {c.selection}; border: 2px solid {c.action}; }}
QComboBox, QSpinBox, QLineEdit {{ background: {c.surface}; border: 1px solid {c.border};
    border-radius: {t.RADIUS_CONTROL}px; padding: 0 12px; min-height: 40px;
    selection-background-color: {c.action}; selection-color: {c.on_action};
    placeholder-text-color: {c.muted}; }}
QComboBox:disabled, QSpinBox:disabled, QLineEdit:disabled {{ color: {c.disabled_text};
    background: {c.disabled_background}; }}
QComboBox {{ font-weight: 600; padding: 0 16px; min-width: 40px; }}
QComboBox::drop-down {{ border: 0; width: 26px; }}
QComboBox::down-arrow {{ image: none; width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {c.surface}; border: 1px solid {c.border};
    selection-background-color: {c.selection}; selection-color: {c.text}; outline: 0; }}
QProgressBar {{ background: {c.track}; border: 1px solid {c.border}; border-radius: 4px; }}
QProgressBar::chunk {{ background: {c.action}; border-radius: 3px; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c.handle}; border-radius: 4px; min-height: 36px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
#player {{ background: {c.player}; border: 1px solid {c.player_border};
    border-radius: {t.RADIUS_CARD}px; }}
#player QPushButton[variant="flat"] {{ color: {c.on_player}; }}
#player QPushButton[variant="flat"]:hover {{ background: {c.player_hover}; }}
#player QPushButton[variant="flat"]:disabled {{ color: {c.capture_disabled_text}; }}
#clock {{ color: {c.on_player}; font-family: Consolas, "DejaVu Sans Mono", monospace;
    font-size: 14px; }}
#play {{ background: {c.play}; border: 2px solid {c.play}; border-radius: 21px; padding: 0;
    min-height: 38px; }}
#play:hover {{ background: {c.play_hover}; border-color: {c.play_hover}; }}
#play:focus {{ border: 2px solid {c.on_player}; }}
#capture {{ background: {c.capture}; color: {c.on_player}; border: 1px solid {c.capture_border};
    font-size: 14px; }}
#capture:hover {{ background: {c.capture_hover}; }}
#capture:disabled {{ color: {c.capture_disabled_text}; }}
#search {{ min-height: 32px; border-radius: 8px; font-size: 13px; padding: 0 8px; }}
QListView {{ background: transparent; border: 0; outline: 0; }}
QListView QPlainTextEdit {{ background: {c.surface}; border: 2px solid {c.action};
    border-radius: 6px; padding: 2px;
    selection-background-color: {c.action}; selection-color: {c.on_action}; }}
QSplitter::handle {{ background: transparent; }}
QToolTip {{ background: {c.tooltip}; color: {c.on_tooltip}; border: 1px solid {c.border};
    padding: 6px; }}
QDialog, QMessageBox, QFileDialog {{ background: {c.background}; }}
QDialog QPlainTextEdit {{ background: {c.surface}; border: 1px solid {c.border};
    border-radius: {t.RADIUS_CONTROL}px; padding: 8px;
    selection-background-color: {c.action}; selection-color: {c.on_action}; }}
QDialog QPlainTextEdit:focus {{ border: 2px solid {c.focus}; }}
QMenu {{ background: {c.surface}; color: {c.text}; border: 1px solid {c.border}; padding: 4px; }}
QMenu::item {{ padding: 6px 24px; background: transparent; }}
QMenu::item:selected {{ background: {c.selection}; color: {c.text}; }}
QMenu::item:disabled {{ color: {c.disabled_text}; }}
QMenu::separator {{ height: 1px; background: {c.border}; margin: 4px 8px; }}
"""
