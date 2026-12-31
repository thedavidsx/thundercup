"""El aviso de la carpeta de FFmpeg: se muestra sin detener el arranque y como texto plano."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from videoscriptio.bootstrap.main import show_notice
from videoscriptio.presentation.viewmodels.messages import ignored_binaries


def test_the_notice_shows_the_path_as_plain_text(qtbot):
    window = QWidget()
    qtbot.addWidget(window)
    text = ignored_binaries(r"C:\<b>ruta</b> que ya no existe\ffmpeg")
    box = show_notice(window, text)
    assert box.isVisible()
    assert box.textFormat() == Qt.TextFormat.PlainText
    assert box.text() == text and "<b>ruta</b>" in box.text()
    assert [button.text() for button in box.buttons()] == ["Aceptar"]
    box.close()
