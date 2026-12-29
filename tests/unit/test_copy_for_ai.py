"""«Copiar para una IA»: la copia pide a Windows no guardarla en el historial ni subirla."""

import pytest

from videoscriptio.application.exports.ai_text import build_ai_text
from videoscriptio.domain.segments import Segment
from videoscriptio.presentation.components.copy_for_ai import NO_TEXT, CopyForAi

# Así nombra Qt un formato registrado de Windows.
WINDOWS_FORMAT = 'application/x-qt-windows-mime;value="{}"'
MARKS = (
    "ExcludeClipboardContentFromMonitorProcessing",
    "CanIncludeInClipboardHistory",
    "CanUploadToCloudClipboard",
)


class Clipboard:
    def __init__(self):
        self.mime = None

    def setMimeData(self, mime):  # noqa: N802 - nombre de Qt
        self.mime = mime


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


def widget(qtbot, text):
    component = CopyForAi(lambda: text)
    qtbot.addWidget(component)
    return component


def test_the_copy_keeps_plain_text_for_editors_and_browsers(qtbot, clipboard):
    widget(qtbot, "[00:00] Hola, ¿cómo están? Año nuevo.").copy_now()
    assert clipboard.mime.hasText()
    assert clipboard.mime.text() == "[00:00] Hola, ¿cómo están? Año nuevo."


def test_the_copy_carries_the_three_windows_marks_with_a_zero(qtbot, clipboard):
    widget(qtbot, "[00:00] Hola.").copy_now()
    for mark in MARKS:
        name = WINDOWS_FORMAT.format(mark)
        assert clipboard.mime.hasFormat(name), mark
        assert bytes(clipboard.mime.data(name)) == b"\x00\x00\x00\x00", mark  # DWORD 0


def test_without_text_the_clipboard_is_left_alone(qtbot, clipboard):
    component = widget(qtbot, "")
    component.copy_now()
    assert clipboard.mime is None and component.feedback.text() == NO_TEXT


@pytest.mark.parametrize(
    ("starts", "expected"), [((0,), "1 párrafo."), ((0, 60_000), "2 párrafos.")]
)
def test_the_notice_counts_paragraphs_and_not_the_header(qtbot, clipboard, starts, expected):
    segments = [
        Segment(f"s{n}", start, start + 2000, "Una frase.") for n, start in enumerate(starts)
    ]
    component = widget(qtbot, build_ai_text(segments))
    component.copy_now()
    assert f"Copiado: {expected}" in component.feedback.text()
