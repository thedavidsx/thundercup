"""Tema claro por defecto (T08R): con el sistema en modo oscuro todo debe leerse."""

from __future__ import annotations

import sys
from itertools import pairwise

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QImage, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QToolTip,
    QWidget,
)

from tests.support.contrast import DISABLED, TEXT, contrast, luminance, measure
from videoscriptio.bootstrap.main import (
    APP_USER_MODEL_ID,
    configure_application,
    icon_path,
    set_windows_app_id,
)
from videoscriptio.presentation.components.header import Header
from videoscriptio.presentation.themes.catalog import LIGHT
from videoscriptio.presentation.themes.palette import build_palette

MIN_CONTRAST = TEXT
MIN_CONTRAST_DISABLED = DISABLED


@pytest.fixture
def dark_system(qapp):
    """Simula Windows en modo oscuro y deja la aplicación configurada como en producción."""
    hints = qapp.styleHints()
    previous_palette = QPalette(qapp.palette())
    previous_sheet = qapp.styleSheet()
    hints.setColorScheme(Qt.ColorScheme.Dark)
    dark = QPalette()
    dark.setColor(QPalette.ColorRole.Window, QColor("#202020"))
    dark.setColor(QPalette.ColorRole.WindowText, QColor("#F0F0F0"))
    dark.setColor(QPalette.ColorRole.Base, QColor("#101010"))
    dark.setColor(QPalette.ColorRole.Text, QColor("#F0F0F0"))
    qapp.setPalette(dark)
    yield qapp
    qapp.setStyleSheet(previous_sheet)
    qapp.setPalette(previous_palette)
    hints.unsetColorScheme()


def rendered_contrast(widget: QWidget) -> float:
    """Contraste entre el fondo (color más frecuente) y el color más lejano a él (el texto)."""
    top = widget.window()
    top.show()
    QApplication.processEvents()
    # Se recorta de la ventana completa: un hijo transparente se vería sin el fondo del padre.
    area = QRect(widget.mapTo(top, QPoint(0, 0)), widget.size())
    image: QImage = top.grab(area).toImage()
    return measure(image)


def test_palette_pairs_meet_minimum_contrast():
    palette = build_palette(LIGHT)
    active = QPalette.ColorGroup.Active
    pairs = [
        (QPalette.ColorRole.WindowText, QPalette.ColorRole.Window),
        (QPalette.ColorRole.Text, QPalette.ColorRole.Base),
        (QPalette.ColorRole.ButtonText, QPalette.ColorRole.Button),
        (QPalette.ColorRole.HighlightedText, QPalette.ColorRole.Highlight),
        (QPalette.ColorRole.ToolTipText, QPalette.ColorRole.ToolTipBase),
        (QPalette.ColorRole.PlaceholderText, QPalette.ColorRole.Base),
        (QPalette.ColorRole.Link, QPalette.ColorRole.Window),
    ]
    for foreground, background in pairs:
        ratio = contrast(palette.color(active, foreground), palette.color(active, background))
        assert ratio >= MIN_CONTRAST, (foreground, ratio)


def test_disabled_text_stays_readable():
    palette = build_palette(LIGHT)
    disabled = QPalette.ColorGroup.Disabled
    ratio = contrast(
        palette.color(disabled, QPalette.ColorRole.ButtonText),
        palette.color(disabled, QPalette.ColorRole.Button),
    )
    assert ratio >= MIN_CONTRAST_DISABLED


def test_application_forces_light_theme_with_dark_system(dark_system):
    configure_application(dark_system)
    if sys.platform == "win32":  # en Linux sin escritorio Qt no informa el esquema
        assert dark_system.styleHints().colorScheme() == Qt.ColorScheme.Light
    window = dark_system.palette().color(QPalette.ColorRole.Window)
    assert luminance(window) > 0.5


def test_message_box_is_readable_with_dark_system(dark_system):
    configure_application(dark_system)
    box = QMessageBox(
        QMessageBox.Icon.Question,
        "VideoScriptio",
        "¿Descargar el modelo de voz?",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
    )
    assert rendered_contrast(message_label(box)) >= MIN_CONTRAST
    assert rendered_contrast(box.button(QMessageBox.StandardButton.Yes)) >= MIN_CONTRAST
    box.close()


def message_label(box: QMessageBox) -> QLabel:
    label = box.findChild(QLabel, "qt_msgbox_label")
    assert label is not None
    return label


def test_menu_is_readable_with_dark_system(dark_system):
    configure_application(dark_system)
    menu = QMenu()
    menu.addAction("Copiar")
    menu.addAction("Pegar")
    menu.addSeparator()
    menu.addAction("Seleccionar todo")
    assert rendered_contrast(menu) >= MIN_CONTRAST
    menu.close()


def test_disabled_menu_item_is_readable_with_dark_system(dark_system):
    configure_application(dark_system)
    menu = QMenu()
    menu.addAction("Pegar").setEnabled(False)
    assert rendered_contrast(menu) >= MIN_CONTRAST_DISABLED
    menu.close()


def test_context_menu_of_text_field_is_readable_with_dark_system(dark_system):
    configure_application(dark_system)
    field = QLineEdit("texto")
    menu = field.createStandardContextMenu()
    assert rendered_contrast(menu) >= MIN_CONTRAST_DISABLED
    menu.close()


def test_combo_popup_is_readable_with_dark_system(dark_system):
    configure_application(dark_system)
    combo = QComboBox()
    combo.addItems(["Automático", "Español", "English"])
    combo.show()
    combo.showPopup()
    QApplication.processEvents()
    assert rendered_contrast(combo.view()) >= MIN_CONTRAST
    combo.hidePopup()
    combo.close()


def test_tooltip_palette_is_readable_with_dark_system(dark_system):
    # El tooltip real no se muestra en pruebas sin puntero: se comprueba su paleta.
    configure_application(dark_system)
    palette = QToolTip.palette()
    ratio = contrast(
        palette.color(QPalette.ColorRole.ToolTipText), palette.color(QPalette.ColorRole.ToolTipBase)
    )
    assert ratio >= MIN_CONTRAST


def test_application_has_product_icon(qapp):
    configure_application(qapp)
    assert not qapp.windowIcon().isNull()
    assert icon_path().endswith("VideoScriptio.ico")
    assert max(size.width() for size in qapp.windowIcon().availableSizes()) >= 48


@pytest.mark.parametrize("width", [911, 999, 1000, 1040, 1100])
def test_the_header_fits_the_product_name_without_squeezing_anything(qtbot, qapp, width):
    configure_application(qapp)
    header = Header()
    qtbot.addWidget(header)
    header.fit(width)
    header.resize(width, header.height())
    header.show()
    QApplication.processEvents()
    rows = header.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly)
    shown = sorted((row for row in rows if row.isVisible()), key=lambda row: row.x())
    squeezed = [(row.width(), row.sizeHint().width()) for row in shown]
    assert all(width_now >= wanted for width_now, wanted in squeezed), squeezed
    assert all(one.geometry().right() < other.x() for one, other in pairwise(shown))


@pytest.mark.skipif(sys.platform != "win32", reason="El identificador es solo de Windows")
def test_windows_app_id_is_defined():
    import ctypes
    from ctypes import wintypes

    set_windows_app_id()
    result = ctypes.c_wchar_p()
    shell32 = ctypes.windll.shell32  # type: ignore[attr-defined]
    shell32.GetCurrentProcessExplicitAppUserModelID.argtypes = [ctypes.POINTER(wintypes.LPWSTR)]
    assert shell32.GetCurrentProcessExplicitAppUserModelID(ctypes.byref(result)) == 0
    assert result.value == APP_USER_MODEL_ID


def test_measure_detects_the_original_failure(dark_system):
    """Antes: el stylesheet fijaba el texto oscuro y el fondo seguía siendo el del sistema."""
    dark_system.setStyle("Fusion")
    dark_system.setStyleSheet("* { color: #172B37; }")
    box = QMessageBox(QMessageBox.Icon.Question, "VideoScriptio", "¿Descargar el modelo de voz?")
    assert rendered_contrast(message_label(box)) < MIN_CONTRAST
    box.close()
