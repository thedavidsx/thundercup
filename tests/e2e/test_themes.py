"""Temas (T12): se leen en todas las etapas, se eligen con la lista y no reinician nada."""

from __future__ import annotations

import time
from dataclasses import replace

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QComboBox,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QStyle,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from tests.support.contrast import (
    DISABLED,
    GRAPHIC,
    TEXT,
    TEXT_HIGH,
    luminances,
    measure,
    pixels,
    ratios,
)
from videoscriptio.application.ports.transcription import InstalledModel
from videoscriptio.application.synchronization.process_video import ProcessVideo
from videoscriptio.bootstrap.composition import build_use_cases, build_window
from videoscriptio.domain.options import CaptureMethod
from videoscriptio.domain.segments import RawSegment
from videoscriptio.presentation.components.form import CheckBox, ComboBox
from videoscriptio.presentation.components.gallery import CAPTURE
from videoscriptio.presentation.components.header import StepButton
from videoscriptio.presentation.components.lost_corrections import LostCorrections
from videoscriptio.presentation.components.timeline import Timeline
from videoscriptio.presentation.components.transcript import SEGMENT
from videoscriptio.presentation.components.widgets import Card, button, label
from videoscriptio.presentation.themes.active import current
from videoscriptio.presentation.themes.catalog import CONTRAST, DARK, LIGHT, MIDNIGHT, THEMES
from videoscriptio.presentation.viewmodels.processing import State

pytestmark = pytest.mark.media
LINES = [
    RawSegment(0, 9000, "Primera escena"),
    RawSegment(10_000, 14_000, "Segunda escena con más texto"),
    RawSegment(20_000, 28_000, "Tercera"),
]
# Las maneras de elegir: «Según el sistema» con Windows en oscuro y en claro, y los cuatro temas.
CASES = [("system", True), ("system", False), ("light", False), ("dark", False),
         ("midnight", False), ("contrast", False)]  # fmt: skip
STAGES = {"importar": 0, "configurar": 1, "revisar": 2, "exportar": 3}


class Silent:
    def record(self, *_args, **_kwargs):
        return None


class ScriptedVoice:
    def execute(self, media, options, workspace, sink, cancellation, collect):
        for line in LINES:
            collect(line)
        return "es"


@pytest.fixture
def isolated(settings, tmp_path):
    """Datos propios: elegir un tema queda en las preferencias y no debe llegar a otras pruebas."""
    return replace(settings, data_dir=tmp_path / "datos")


def open_window(qtbot, settings, video):
    use_cases = build_use_cases(settings)
    process = ProcessVideo(use_cases.process_video._extract_captures, ScriptedVoice(), Silent())
    window = build_window(replace(use_cases, process_video=process), settings)
    window.configure.model._installed = InstalledModel("doble", "/m")
    window.ask = lambda *_: True
    qtbot.addWidget(window)
    window.resize(1440, 2000)  # sin desplazamiento: todo queda a la vista
    window.show()
    window.session.open(str(video))
    qtbot.waitUntil(lambda: window.session.media is not None, timeout=10_000)
    return window


@pytest.fixture
def window(qtbot, isolated, scenes_video):
    window = open_window(qtbot, isolated, scenes_video)
    yield window
    window.close()


@pytest.fixture
def reviewed(qtbot, window):
    """La ventana con el video ya procesado: texto, capturas y revisión."""
    window.configure.update(method=CaptureMethod.INTERVAL, interval_ms=5000)
    window.configure_page.start.click()
    qtbot.waitUntil(lambda: window.stages.currentIndex() == 2, timeout=30_000)
    window.review.include(window.review.review.captures[4].id, False)
    return window


def show_case(window, key: str, system_dark: bool) -> None:
    window.themes._system_is_dark = lambda: system_dark
    window.themes.preview(key)
    QApplication.processEvents()


def text_of(widget: QWidget) -> str:
    if isinstance(widget, QLabel):
        return widget.text()
    if isinstance(widget, QAbstractButton):
        return widget.text().strip()
    if isinstance(widget, QLineEdit):
        return widget.text() or widget.placeholderText()
    if isinstance(widget, QComboBox):
        return widget.currentText()
    return ""


def audit(root: QWidget, theme, *, note: str = "") -> tuple[int, list[str]]:
    """Mide el contraste de cada texto visible. Devuelve cuántos midió y los que no cumplen."""
    QApplication.processEvents()
    image: QImage = root.grab().toImage()
    bad, measured = [], 0
    for widget in root.findChildren(QWidget):
        if not text_of(widget) or not widget.isVisibleTo(root) or widget.visibleRegion().isEmpty():
            continue
        area = widget.visibleRegion().boundingRect().translated(widget.mapTo(root, QPoint(0, 0)))
        needed = DISABLED if not widget.isEnabled() else TEXT_HIGH if theme is CONTRAST else TEXT
        ratio = measure(image, area)
        measured += 1
        if ratio < needed:
            name = widget.objectName() or type(widget).__name__
            bad.append(f"{note}{name} «{text_of(widget)[:30]}» {ratio:.2f} < {needed}")
    return measured, bad


def audit_rows(window, theme) -> list[str]:
    """Lo que dibujan los delegados: la hora y el texto de cada frase de la transcripción."""
    page = window.review_page
    view, bad = page.transcript, []
    QApplication.processEvents()
    image: QImage = window.grab().toImage()
    needed = TEXT_HIGH if theme is CONTRAST else TEXT
    for row in range(view.model().rowCount()):
        rect = view.visualRect(view.model().index(row))
        origin = view.viewport().mapTo(window, rect.topLeft())
        for part, (left, width) in {"hora": (10, 60), "texto": (70, rect.width() - 80)}.items():
            area = rect.translated(origin - rect.topLeft())
            area.setLeft(origin.x() + left)
            area.setWidth(width)
            ratio = measure(image, area)
            if ratio < needed:
                bad.append(f"frase {row} {part} {ratio:.2f} < {needed}")
    return bad


@pytest.mark.parametrize(("key", "system_dark"), CASES, ids=lambda case: str(case))
def test_every_text_of_every_stage_is_readable(reviewed, qtbot, key, system_dark):
    window = reviewed
    show_case(window, key, system_dark)
    theme = window.themes.theme
    total, bad = 0, []
    for name, index in STAGES.items():
        window.show_stage(index)
        if index == 3:
            qtbot.waitUntil(lambda: window.export.plan is not None, timeout=10_000)
        measured, found = audit(window, theme, note=f"[{name}] ")
        assert measured >= 6, f"{name}: solo se midieron {measured} textos"
        total += measured
        bad += found
        if index == 2:
            bad += audit_rows(window, theme)
    window.show_stage(1)
    window.configure_stage.setCurrentWidget(window.processing_page)
    measured, found = audit(window, theme, note="[procesando] ")
    total += measured
    bad += found
    assert not bad, bad
    assert total >= 80


def test_the_logo_reads_in_every_theme(window):
    for theme in THEMES.values():
        window.themes.preview(theme.key)
        QApplication.processEvents()
        logo = window.header.findChild(QSvgWidget)
        image = window.grab().toImage()
        origin = logo.mapTo(window, QPoint(0, 0))
        block = pixels(image)[
            origin.y() : origin.y() + logo.height(), origin.x() : origin.x() + logo.width()
        ]
        lum = luminances(block.reshape(-1, 3).astype(float))
        background = lum[0]  # la esquina es el fondo de la cabecera
        share = float((ratios(lum, background) >= GRAPHIC).mean())
        assert share > 0.12, (theme.key, share)


def page_widgets() -> QWidget:
    """Los estados que las etapas esconden hasta que ocurren: avisos, errores, deshabilitados."""
    host = QWidget()
    outer = QVBoxLayout(host)
    for parent in (outer, None):
        card = Card(padding=16, spacing=6) if parent is None else None
        target = card.body if card else outer
        for role in ("title", "section", "strong", "muted", "meta", "note", "error", "body"):
            target.addWidget(label(f"Texto {role}", role))  # type: ignore[arg-type]
        for variant in ("normal", "primary", "flat"):
            for enabled in (True, False):
                widget = button(f"Botón {variant}", variant)  # type: ignore[arg-type]
                widget.setEnabled(enabled)
                target.addWidget(widget)
        for checked in (True, False):
            for enabled in (True, False):
                box = CheckBox("Casilla")
                box.setChecked(checked)
                box.setEnabled(enabled)
                target.addWidget(box)
        combo = ComboBox("Lista", [("Español", 1), ("English", 2)])
        target.addWidget(combo)
        field = QLineEdit("Texto escrito")
        empty = QLineEdit()
        empty.setPlaceholderText("Buscar texto…")
        off = QLineEdit("Apagado")
        off.setEnabled(False)
        for widget in (field, empty, off):
            target.addWidget(widget)
        if card:
            outer.addWidget(card)
    host.resize(520, 1500)
    return host


@pytest.mark.parametrize("theme", list(THEMES.values()), ids=lambda theme: theme.key)
def test_states_that_the_stages_hide_are_readable(window, theme):
    window.themes.preview(theme.key)
    host = page_widgets()
    host.show()
    measured, bad = audit(host, theme)
    host.close()
    assert measured >= 30
    assert not bad, bad


@pytest.mark.parametrize("theme", list(THEMES.values()), ids=lambda theme: theme.key)
def test_the_box_of_lost_corrections_is_readable(window, theme):
    window.themes.preview(theme.key)
    box = LostCorrections(2, "[00:10] Primera corrección\n\n[01:02] Segunda", window)
    box.show()
    box.feedback.setText("Copiado. Pégalo donde quieras.")  # sin tocar el portapapeles real
    measured, bad = audit(box, theme)
    needed = TEXT_HIGH if theme is CONTRAST else TEXT
    listed = measure(box.listing.viewport().grab().toImage())
    box.close()
    assert measured >= 5
    assert not bad, bad
    assert listed >= needed


@pytest.mark.parametrize("theme", list(THEMES.values()), ids=lambda theme: theme.key)
def test_dialogs_and_menus_are_readable(window, theme):
    window.themes.preview(theme.key)
    needed = TEXT_HIGH if theme is CONTRAST else TEXT
    box = QMessageBox(
        QMessageBox.Icon.Warning, "VideoScriptio", "¿Procesar de nuevo?", parent=window
    )
    box.setInformativeText("Se reemplazarán el texto, las capturas y las correcciones actuales.")
    box.addButton("Procesar de nuevo", QMessageBox.ButtonRole.DestructiveRole)
    box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
    box.show()
    measured, bad = audit(box, theme)
    box.close()
    assert measured >= 4
    assert not bad, bad
    menu = QMenu()
    menu.addAction("Copiar")
    menu.addAction("Seleccionar todo")
    menu.show()
    QApplication.processEvents()
    assert measure(menu.grab().toImage()) >= needed
    menu.close()
    off = QMenu()
    off.addAction("Pegar").setEnabled(False)
    off.show()
    QApplication.processEvents()
    assert measure(off.grab().toImage()) >= DISABLED
    off.close()
    combo = QComboBox(window)
    combo.addItems(["Automático", "Español", "English"])
    combo.show()
    combo.showPopup()
    QApplication.processEvents()
    assert measure(combo.view().grab().toImage()) >= needed
    combo.hidePopup()
    combo.close()


# --- la lista de temas de la cabecera


def test_the_button_is_in_every_stage_and_control_k_opens_the_list(reviewed, qtbot):
    window = reviewed
    for index in STAGES.values():
        window.show_stage(index)
        if index == 3:
            qtbot.waitUntil(lambda: window.export.plan is not None, timeout=10_000)
        assert window.header.theme_button.isVisible()
        assert window.header.theme_button.text() == "Tema"
        window.activateWindow()
        qtbot.waitUntil(window.isActiveWindow, timeout=3000)
        page = window.stages.currentWidget()
        page.setFocus()
        qtbot.keyClick(page, Qt.Key.Key_K, Qt.KeyboardModifier.ControlModifier)
        try:
            qtbot.waitUntil(lambda: window.theme_picker.menu is not None, timeout=2000)
        except Exception:
            pytest.fail(f"etapa {index}: ventana activa={window.isActiveWindow()}")
        names = [action.text() for action in window.theme_picker.menu.actions()]
        assert names == ["Según el sistema", "Claro", "Oscuro", "Azul noche", "Alto contraste"]
        qtbot.keyClick(window.theme_picker.menu, Qt.Key.Key_Escape)
        qtbot.waitUntil(lambda: window.theme_picker.menu is None, timeout=2000)
    narrow = window.header
    narrow.fit(900)
    assert narrow.theme_button.isVisible()  # a diferencia de «Procesamiento local», no se oculta


def open_list(window, qtbot) -> QMenu:
    window.header.theme_button.click()
    qtbot.waitUntil(lambda: window.theme_picker.menu is not None, timeout=2000)
    menu = window.theme_picker.menu
    qtbot.waitUntil(lambda: menu.activeAction() is not None, timeout=2000)
    return menu


def test_walking_the_list_with_the_keyboard_previews_and_escape_goes_back(window, qtbot, isolated):
    assert window.themes.theme is LIGHT
    menu = open_list(window, qtbot)
    assert menu.activeAction().text() == "Claro"
    qtbot.keyClick(menu, Qt.Key.Key_Down)  # Oscuro
    assert window.themes.theme is DARK
    qtbot.keyClick(menu, Qt.Key.Key_Down)  # Azul noche
    assert window.themes.theme is MIDNIGHT
    assert QApplication.instance().palette().window().color().name().upper() == MIDNIGHT.background
    assert window.themes.choice == "light"  # solo se está viendo
    qtbot.keyClick(menu, Qt.Key.Key_Escape)
    qtbot.waitUntil(lambda: window.theme_picker.menu is None, timeout=2000)
    assert window.themes.theme is LIGHT
    assert QApplication.instance().palette().window().color().name().upper() == LIGHT.background
    assert not (isolated.data_dir / "preferencias.json").exists()  # no se guardó nada


def test_enter_keeps_the_theme_and_it_is_remembered(window, qtbot, isolated):
    menu = open_list(window, qtbot)
    qtbot.keyClick(menu, Qt.Key.Key_Down)
    qtbot.keyClick(menu, Qt.Key.Key_Down)
    qtbot.keyClick(menu, Qt.Key.Key_Down)  # Alto contraste
    assert window.themes.theme is CONTRAST
    qtbot.keyClick(menu, Qt.Key.Key_Return)
    qtbot.waitUntil(lambda: window.theme_picker.menu is None, timeout=2000)
    assert window.themes.theme is CONTRAST
    assert window.themes.choice == "contrast"
    assert '"theme": "contrast"' in (isolated.data_dir / "preferencias.json").read_text("utf8")


def test_the_pointer_previews_and_a_click_keeps_the_theme(window, qtbot):
    menu = open_list(window, qtbot)
    dark = next(a for a in menu.actions() if a.text() == "Oscuro")
    point = menu.actionGeometry(dark).center()
    far = QPoint(
        point.x() + 40, point.y()
    )  # un primer movimiento: el menú ignora el que no se desplaza
    for where in (far, point):
        move = QMouseEvent(
            QEvent.Type.MouseMove, QPointF(where), QPointF(menu.mapToGlobal(where)),
            Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
        )  # fmt: skip
        QApplication.sendEvent(menu, move)
    assert menu.activeAction() is dark
    assert window.themes.theme is DARK
    assert window.themes.choice == "light"
    qtbot.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.actionGeometry(dark).center())
    qtbot.waitUntil(lambda: window.theme_picker.menu is None, timeout=2000)
    assert window.themes.theme is DARK
    assert window.themes.choice == "dark"


def test_closing_the_list_by_clicking_outside_goes_back(window, qtbot):
    menu = open_list(window, qtbot)
    qtbot.keyClick(menu, Qt.Key.Key_Down)
    assert window.themes.theme is DARK
    menu.close()
    qtbot.waitUntil(lambda: window.theme_picker.menu is None, timeout=2000)
    assert window.themes.theme is LIGHT


def test_the_accessible_name_tells_the_current_theme(window):
    assert window.header.theme_button.accessibleName() == "Tema: Claro"
    window.themes.commit("midnight")
    assert window.header.theme_button.accessibleName() == "Tema: Azul noche"


# --- recordar entre sesiones


def test_the_chosen_theme_comes_back_when_the_application_opens_again(
    qtbot, isolated, scenes_video
):
    first = open_window(qtbot, isolated, scenes_video)
    first.themes.commit("midnight")
    first.close()
    second = open_window(qtbot, isolated, scenes_video)
    assert second.themes.theme is MIDNIGHT
    assert second.themes.choice == "midnight"
    assert QApplication.instance().palette().window().color().name().upper() == MIDNIGHT.background
    second.close()


@pytest.mark.parametrize("content", ["{roto", '{"theme": "rosa"}', '{"theme": 5}', "[]", ""])
def test_a_damaged_preference_opens_in_light(qtbot, isolated, scenes_video, content):
    isolated.data_dir.mkdir(parents=True)
    (isolated.data_dir / "preferencias.json").write_text(content, "utf8")
    window = open_window(qtbot, isolated, scenes_video)
    assert window.themes.theme is LIGHT
    window.close()


def test_without_a_choice_it_opens_in_light_even_with_windows_in_dark(
    qtbot, isolated, scenes_video
):
    window = open_window(qtbot, isolated, scenes_video)
    assert window.themes.theme is LIGHT
    window.close()


def test_following_the_system_changes_when_windows_changes(window):
    window.themes._system_is_dark = lambda: False
    window.themes.commit("system")
    assert window.themes.theme is LIGHT
    window.themes._system_is_dark = lambda: True
    QApplication.instance().styleHints().colorSchemeChanged.emit(Qt.ColorScheme.Dark)
    assert window.themes.theme is DARK
    assert window.themes.choice == "system"
    window.themes._system_is_dark = lambda: False
    QApplication.instance().styleHints().colorSchemeChanged.emit(Qt.ColorScheme.Light)
    assert window.themes.theme is LIGHT


# --- cambiar de tema no reinicia nada


def test_switching_theme_while_the_video_plays_does_not_interrupt_it(reviewed, qtbot):
    window = reviewed
    player, media = window.player, window.session.media
    window.player.seek(2000)
    qtbot.waitUntil(lambda: window.player.position_ms >= 2000, timeout=5000)
    window.player.toggle()
    qtbot.waitUntil(lambda: window.player.playing, timeout=5000)
    qtbot.waitUntil(lambda: window.player.position_ms > 2400, timeout=10_000)
    seen = window.player.position_ms
    for key in ("dark", "midnight", "contrast", "light"):
        window.themes.preview(key)
        QApplication.processEvents()
        assert window.player.playing
        assert window.player.position_ms >= seen
        seen = window.player.position_ms
    qtbot.waitUntil(lambda: window.player.position_ms > seen + 300, timeout=10_000)
    assert window.player is player
    assert window.session.media is media
    assert window.player.playing
    window.player.toggle()


def test_walking_the_list_is_fast_enough_to_preview_on_every_key(reviewed):
    window = reviewed
    window.themes.preview("dark")  # el primer cambio calienta cachés
    start = time.perf_counter()
    for key in ("midnight", "contrast", "light", "dark") * 3:
        window.themes.preview(key)
        QApplication.processEvents()
    each = (time.perf_counter() - start) / 12
    # Medido el 27-dic-2026 en este equipo: unos 260 ms. El tope solo atrapa una regresión grande.
    assert each < 1.0, f"{each * 1000:.0f} ms por cambio"


def test_switching_theme_keeps_the_review(reviewed):
    window = reviewed
    before = (
        [(c.id, c.included) for c in window.review.review.captures],
        [s.id for s in window.review.segments],
        window.review_page.counter.text(),
        window.session.has_unsaved_changes,
    )
    for key in ("contrast", "dark", "light"):
        window.themes.commit(key)
    after = (
        [(c.id, c.included) for c in window.review.review.captures],
        [s.id for s in window.review.segments],
        window.review_page.counter.text(),
        window.session.has_unsaved_changes,
    )
    assert before == after
    assert window.stages.currentIndex() == 2


def test_switching_theme_while_processing_does_not_interrupt_it(qtbot, window):
    window.configure.update(method=CaptureMethod.INTERVAL, interval_ms=1000)
    window.configure_page.start.click()
    qtbot.waitUntil(lambda: (window.processing.percent or 0) >= 10, timeout=20_000)
    assert window.processing.running
    for key in ("dark", "midnight", "contrast", "light", "dark"):
        window.themes.preview(key)
        QApplication.processEvents()
        assert window.processing.running
        assert window.stages.currentIndex() == 1
    window.themes.commit("midnight")
    assert window.processing.running
    qtbot.waitUntil(lambda: window.processing.state is State.DONE, timeout=60_000)
    assert len(window.processing.result.captures) == 30


def test_switching_theme_while_exporting_the_dialog_keeps_the_stage(reviewed, qtbot):
    window = reviewed
    window.show_stage(3)
    qtbot.waitUntil(lambda: window.export.plan is not None, timeout=10_000)
    for key in ("dark", "contrast", "light"):
        window.themes.preview(key)
        QApplication.processEvents()
        assert window.stages.currentIndex() == 3
        assert window.export.plan is not None


# --- foco, selección y segmento activo sin depender del color


def render(widget: QWidget) -> QImage:
    """Lo que se ve del control, con el fondo de su ventana."""
    top = widget.window()
    return top.grab(QRect(widget.mapTo(top, QPoint(0, 0)), widget.size())).toImage()


def luminance_difference(first: QImage, second: QImage) -> tuple[float, int]:
    """Mayor cambio de luminancia relativa entre dos imágenes y cuántos píxeles cambiaron."""
    la = luminances(pixels(first).reshape(-1, 3).astype(float))
    lb = luminances(pixels(second).reshape(-1, 3).astype(float))
    ratio = ratios(la, lb)
    return float(ratio.max()), int((ratio > 1.5).sum())


class FocusedCheckBox(CheckBox):
    focused = False

    def hasFocus(self) -> bool:  # noqa: N802
        return self.focused


class FocusedStep(StepButton):
    focused = False

    def hasFocus(self) -> bool:  # noqa: N802
        return self.focused


class FocusedTimeline(Timeline):
    focused = False

    def hasFocus(self) -> bool:  # noqa: N802
        return self.focused


def paint_cell(view, row: int, state: QStyle.StateFlag) -> QImage:
    """Una celda de lista tal como la dibuja su delegado, con ese estado, sobre la tarjeta."""
    index = view.model().index(row)
    size = view.visualRect(index).size()
    image = QImage(size, QImage.Format.Format_RGB32)
    image.fill(QColor(current().surface))
    option = QStyleOptionViewItem()
    option.rect = QRect(QPoint(0, 0), size)
    option.state = state
    option.font = view.font()
    option.widget = view
    painter = QPainter(image)
    view.itemDelegate().paint(painter, option, index)
    painter.end()
    return image


def need_difference(failures: list[str], theme, what: str, before: QImage, after: QImage) -> None:
    ratio, changed = luminance_difference(before, after)
    if ratio < GRAPHIC or changed < 15:
        failures.append(f"{theme.key}: {what} (contraste {ratio:.2f}, píxeles {changed})")


def test_focus_selection_and_active_segment_differ_in_luminance_not_only_in_hue(reviewed):
    window, failures = reviewed, []
    view, gallery = window.review_page.transcript, window.review_page.gallery
    first = view.segments.index(0).data(SEGMENT).id
    host = QWidget()
    layout = QVBoxLayout(host)
    box, step, line = FocusedCheckBox("Casilla"), FocusedStep(1, "Importar"), FocusedTimeline()
    line.setRange(0, 1000)
    line.setValue(400)
    for widget in (box, step, line):
        layout.addWidget(widget)
    host.resize(400, 300)
    for theme in THEMES.values():
        window.themes.preview(theme.key)
        host.show()
        QApplication.processEvents()
        # La casilla: marcada, y con foco.
        box.setChecked(False)
        plain = render(box)
        box.setChecked(True)
        need_difference(failures, theme, "casilla marcada", plain, render(box))
        marked = render(box)
        box.focused = True
        need_difference(failures, theme, "casilla con foco", marked, render(box))
        box.focused = False
        # La etapa actual y su foco.
        step.setChecked(False)
        idle = render(step)
        step.setChecked(True)
        need_difference(failures, theme, "etapa actual", idle, render(step))
        current_step = render(step)
        step.focused = True
        need_difference(failures, theme, "foco de etapa", current_step, render(step))
        step.focused = False
        # El foco de la línea de tiempo.
        quiet = render(line)
        line.focused = True
        need_difference(failures, theme, "foco de la línea de tiempo", quiet, render(line))
        line.focused = False
        # El segmento activo y el foco de una frase.
        view.segments.set_active(None)
        plain_row = paint_cell(view, 0, QStyle.StateFlag.State_None)
        view.segments.set_active(first)
        active_row = paint_cell(view, 0, QStyle.StateFlag.State_None)
        need_difference(failures, theme, "segmento activo", plain_row, active_row)
        need_difference(
            failures, theme, "foco de frase", active_row,
            paint_cell(view, 0, QStyle.StateFlag.State_HasFocus),
        )  # fmt: skip
        # La captura de la posición actual, su foco y su inclusión.
        gallery.captures.set_current(None)
        plain_cell = paint_cell(gallery, 0, QStyle.StateFlag.State_None)
        gallery.captures.set_current(gallery.captures.index(0).data(CAPTURE).id)
        current_cell = paint_cell(gallery, 0, QStyle.StateFlag.State_None)
        need_difference(failures, theme, "captura actual", plain_cell, current_cell)
        need_difference(
            failures, theme, "foco de captura", current_cell,
            paint_cell(gallery, 0, QStyle.StateFlag.State_HasFocus),
        )  # fmt: skip
        capture = gallery.captures.index(0).data(CAPTURE)
        window.review.include(capture.id, False)
        excluded = paint_cell(gallery, 0, QStyle.StateFlag.State_None)
        window.review.include(capture.id, True)
        need_difference(failures, theme, "captura sin incluir", current_cell, excluded)
    host.close()
    assert not failures, failures


def test_a_focus_mark_of_the_button_is_drawn_by_the_stylesheet_in_every_theme(window):
    """Los botones usan :focus del stylesheet: su borde de foco es del color de foco del tema."""
    for theme in THEMES.values():
        window.themes.preview(theme.key)
        sheet = QApplication.instance().styleSheet()
        assert f"border: 2px solid {theme.focus}" in sheet
