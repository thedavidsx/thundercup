from __future__ import annotations

import sys
from importlib.resources import files
from types import TracebackType

from PySide6.QtCore import QLoggingCategory, Qt
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

from videoscriptio.bootstrap.composition import (
    build_use_cases,
    build_window,
    ignored_binaries_notice,
)
from videoscriptio.bootstrap.settings import load_settings
from videoscriptio.domain.errors import VideoScriptioError
from videoscriptio.infrastructure.filesystem.migration import migrate_data_folder
from videoscriptio.infrastructure.logging.events import log_to_file, record_failure
from videoscriptio.presentation.themes import tokens
from videoscriptio.presentation.themes.catalog import LIGHT
from videoscriptio.presentation.themes.palette import apply_theme
from videoscriptio.presentation.viewmodels.messages import message

ICON_FILE = "VideoScriptio.ico"
# Identificador propio: sin él Windows agrupa la ventana bajo python.exe y muestra su icono.
APP_USER_MODEL_ID = "VideoScriptio.VideoScriptio.1"


def set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    import ctypes

    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)


def icon_path() -> str:
    resources = files("videoscriptio.presentation.resources")
    return str((resources / ICON_FILE).as_posix())  # type: ignore[attr-defined]


def configure_application(app: QApplication) -> None:
    # S09: el reproductor de Qt escribe la ruta del video en la salida de errores.
    QLoggingCategory.setFilterRules("qt.multimedia.*=false")
    app.setApplicationName("VideoScriptio")
    app.setWindowIcon(QIcon(icon_path()))
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(tokens.SANS)
    app.setFont(font)
    # Claro hasta que se lea el tema recordado: así se ve también un aviso de arranque.
    apply_theme(app, LIGHT)


def record_unhandled(
    _kind: type[BaseException], error: BaseException, trace: TracebackType | None
) -> None:
    """S09: lo que nadie atrapó se registra sin su mensaje y no se imprime, que lo mostraría."""
    record_failure(error.with_traceback(trace))


def show_notice(parent: QWidget, text: str) -> QMessageBox:
    """Un aviso que no detiene el arranque. Como texto plano: la ruta viene del entorno."""
    box = QMessageBox(QMessageBox.Icon.Information, "VideoScriptio", "", parent=parent)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(text)
    box.addButton("Aceptar", QMessageBox.ButtonRole.AcceptRole)
    box.open()
    return box


def main() -> int:
    sys.excepthook = record_unhandled
    set_windows_app_id()
    app = QApplication(sys.argv)
    configure_application(app)
    try:
        settings = load_settings()
        # Antes que nada que lea o cree la carpeta de datos: preferencias, registro y modelos.
        migrate_data_folder(settings.data_dir)
        log_to_file(settings.data_dir / "registro" / "videoscriptio.log")
        use_cases = build_use_cases(settings)
        use_cases.workspaces.recover()
        window = build_window(use_cases, settings)
    except VideoScriptioError as error:
        QMessageBox.critical(None, "VideoScriptio", message(error.code))
        return 1
    window.show_placed()
    if notice := ignored_binaries_notice(use_cases, settings):
        show_notice(window, notice)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
