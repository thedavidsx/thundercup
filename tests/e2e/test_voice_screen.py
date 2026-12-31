"""T11 en la interfaz real: palabras propias, modelos a elegir y «Copiar para una IA»."""

from dataclasses import replace

import pytest
from PySide6.QtWidgets import QLabel, QWidget

from videoscriptio.application.exports.ai_text import AI_HEADER
from videoscriptio.application.ports.transcription import InstalledModel
from videoscriptio.application.synchronization.process_video import ProcessVideo
from videoscriptio.bootstrap.composition import build_use_cases, build_window
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.options import CaptureMethod
from videoscriptio.domain.segments import RawSegment
from videoscriptio.domain.voice_prompt import MAX_NAMES_CHARS

pytestmark = pytest.mark.media
LINES = [
    RawSegment(0, 9000, "ola esto es la primera frase."),
    RawSegment(10_000, 14_000, "Y esta es la segunda."),
    RawSegment(25_000, 29_000, "Cerramos aquí."),
]


class Silent:
    def record(self, *_args, **_kwargs):
        return None


class ScriptedVoice:
    def execute(self, media, options, workspace, sink, cancellation, collect):
        for line in LINES:
            collect(line)
        return "es"


class Clipboard:
    def __init__(self):
        self.text = ""

    def setMimeData(self, mime):  # noqa: N802 - nombre de Qt
        self.text = mime.text()


@pytest.fixture
def clipboard(monkeypatch):
    """Un portapapeles de mentira: la prueba no toca el de la persona que la corre."""
    fake = Clipboard()

    class Application:
        @staticmethod
        def clipboard():
            return fake

    monkeypatch.setattr(
        "videoscriptio.presentation.components.copy_for_ai.QGuiApplication", Application
    )
    return fake


@pytest.fixture
def window(qtbot, settings, scenes_video, tmp_path):
    isolated = replace(settings, data_dir=tmp_path / "datos")
    use_cases = build_use_cases(isolated)
    process = ProcessVideo(use_cases.process_video._extract_captures, ScriptedVoice(), Silent())
    window = build_window(replace(use_cases, process_video=process), isolated)
    window.configure.model._installed = InstalledModel("doble", "/m")
    window.ask = lambda *_: True
    qtbot.addWidget(window)
    window.show()
    window.session.open(str(scenes_video))
    qtbot.waitUntil(lambda: window.session.media is not None, timeout=10_000)
    yield window
    window.close()


def review(window, qtbot):
    window.configure.update(method=CaptureMethod.INTERVAL, interval_ms=5000)
    window.configure_page.start.click()
    qtbot.waitUntil(lambda: window.stages.currentIndex() == 2, timeout=30_000)
    return window.review_page


# --- palabras propias


def test_the_names_field_is_optional_empty_by_default_and_bounded(window):
    page = window.configure_page
    assert page.names.text() == "" and window.configure.options.hotwords == ""
    assert page.names.maxLength() == MAX_NAMES_CHARS
    assert page.names.placeholderText()
    page.names.setText("  Marcela   Soto, ACME ")
    page.names.textEdited.emit(page.names.text())
    assert window.configure.options.hotwords == "Marcela Soto, ACME"
    assert page.names.text() == "  Marcela   Soto, ACME "  # no se reescribe mientras se teclea


def test_the_names_field_takes_the_whole_width_below_its_label(window, qtbot):
    """Antes iba a la derecha de la etiqueta y cortaba el comienzo de un texto largo."""
    page = window.configure_page
    page.resize(760, 900)
    page.show()
    qtbot.waitUntil(lambda: page.names.isVisible(), timeout=3000)
    row = page.names_row
    label_bottom = max(
        child.mapTo(row, child.rect().bottomLeft()).y()
        for child in row.findChildren(QLabel)
        if child.isVisible() and child is not page.names
    )
    assert page.names.mapTo(row, page.names.rect().topLeft()).y() >= label_bottom
    assert page.names.width() >= row.width() - 4  # llena el ancho de la fila
    assert row.width() > 400  # y la fila es ancha: no queda un campo de 220 px


def test_the_names_field_only_shows_with_transcription_and_clears_with_a_new_video(
    window, scenes_video, qtbot
):
    page = window.configure_page
    assert page.names_row.isVisibleTo(page)
    page.transcribe.click()
    assert not page.names_row.isVisibleTo(page)
    page.transcribe.click()
    window.configure.update(hotwords="ACME")
    assert page.names.text() == "ACME"
    window.session._opened(window.session.media)
    assert page.names.text() == "" and window.configure.options.hotwords == ""


# --- modelos


def test_the_screen_shows_both_models_with_size_and_difference_and_who_is_in_use(window):
    page = window.configure_page
    for key in ("precise", "small"):
        assert page.findChild(QWidget, f"model-{key}").isVisibleTo(page)
    texts = " ".join(label.text() for label in page.findChildren(type(page.model_text)))
    assert "Precisa (recomendada)" in texts and "Liviana" in texts
    assert "1,6 GB" in texts and "486 MB" in texts
    assert page.model_text.text() == "Modelo en uso: «doble», un modelo de tu equipo"
    assert "model.bin" in page.model_folder_hint.text()


def test_choosing_a_file_that_is_not_model_bin_tells_the_person_what_to_pick(window):
    page = window.configure_page
    window.configure.model.use_file("C:/algo/config.json")
    assert page.model_error.isVisibleTo(page)
    assert "model.bin" in page.model_error.text()


def test_the_model_buttons_are_disabled_while_one_downloads(window):
    page = window.configure_page
    window.configure.model.downloading = "precise"
    window.configure.model.changed.emit()
    buttons = [
        b for b in page.findChildren(type(page.model_cancel)) if "modelo" in b.accessibleName()
    ]
    assert buttons and not any(b.isEnabled() for b in buttons)
    assert page.model_bar.isVisibleTo(page) and page.model_cancel.isVisibleTo(page)
    assert not page.model_folder.isVisibleTo(page)


class Unreachable:
    """El sitio del modelo responde con un error. Cuenta cuántas veces se lo intentó."""

    def __init__(self):
        self.calls = 0

    def fetch(self, url, consume, offset=0, restart=lambda: None):
        self.calls += 1
        raise VideoScriptioError(ErrorCode.DOWNLOAD_HTTP, 502)


def test_a_failed_download_offers_retry_and_a_model_of_my_own(window, qtbot):
    page, model = window.configure_page, window.configure.model
    server = model._models._models._downloader = Unreachable()
    assert not page.model_retry.isVisibleTo(page)
    model.install("small")
    qtbot.waitUntil(lambda: not model.downloading, timeout=5000)
    assert "502" in page.model_error.text()
    assert page.model_retry.text() == "Reintentar"
    assert page.model_retry.isVisibleTo(page) and page.model_folder.isVisibleTo(page)
    assert page.model_folder.text() == "Usar uno de mi equipo"
    page.model_retry.click()
    assert model.downloading == "small" and not page.model_retry.isVisibleTo(page)
    qtbot.waitUntil(lambda: not model.downloading, timeout=5000)
    assert server.calls == 2 and page.model_retry.isVisibleTo(page)


# --- copiar para una IA


def test_review_copies_the_text_as_paragraphs_with_the_corrections(window, qtbot, clipboard):
    page = review(window, qtbot)
    window.review.edit("s000001", "Hola, esto es la primera frase.")
    page.copy_ai.copy.click()
    assert clipboard.text == window.review.text_for_ai
    header, _, paragraphs = clipboard.text.partition("\n\n")
    assert header == AI_HEADER
    assert paragraphs.startswith("[00:00] Hola, esto es la primera frase. Y esta es la segunda.")
    assert "\n\n[00:25] Cerramos aquí." in paragraphs
    shown = [segment.text for segment in window.review.review.segments]
    body = [w for p in paragraphs.split("\n\n") for w in p.split(" ", 1)[1].split()]
    assert body == " ".join(shown).split()
    assert "Copiado: 2 párrafos" in page.copy_ai.feedback.text()
    assert "![" not in clipboard.text and ".png" not in clipboard.text


def test_the_copied_notice_goes_away_when_the_text_changes(window, qtbot, clipboard):
    page = review(window, qtbot)
    page.copy_ai.copy.click()
    assert page.copy_ai.feedback.text()
    window.review.edit("s000003", "Terminamos aquí.")
    assert page.copy_ai.feedback.text() == ""


def test_the_button_follows_the_text_not_the_search(window, qtbot, clipboard):
    page = review(window, qtbot)
    page.search.setText("segunda")
    page.copy_ai.copy.click()
    assert (
        "primera" in clipboard.text and "Cerramos" in clipboard.text
    )  # copia todo, no lo filtrado
    assert page.copy_ai.feedback.text()  # buscar no borra el aviso


def test_export_offers_the_same_text(window, qtbot, clipboard):
    review(window, qtbot)
    window.review.edit("s000002", "Y esta es la segunda parte.")
    window.review_page.export.click()
    qtbot.waitUntil(lambda: window.export.summary is not None, timeout=5000)
    page = window.export_page
    assert page.ai.isVisibleTo(page)
    page.copy_ai.copy.click()
    assert clipboard.text == window.review.text_for_ai
    assert "segunda parte" in clipboard.text


def test_without_text_the_button_is_not_offered(window, qtbot, clipboard):
    window.configure.update(transcribe=False)
    page = review(window, qtbot)
    assert not page.text_panel.isVisibleTo(page)
    window.review_page.export.click()
    qtbot.waitUntil(lambda: window.export.summary is not None, timeout=5000)
    assert not window.export_page.ai.isVisibleTo(window.export_page)
    page.copy_ai.copy_now()
    assert clipboard.text == "" and page.copy_ai.feedback.text() == "No hay texto para copiar."


def test_nothing_is_sent_anywhere_when_copying(window, qtbot, clipboard, monkeypatch):
    import socket

    def refuse(*_a, **_k):
        raise AssertionError("copiar no debe abrir conexiones")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    page = review(window, qtbot)
    page.copy_ai.copy.click()
    assert clipboard.text
