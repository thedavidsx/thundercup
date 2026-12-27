from __future__ import annotations

import sys
from importlib.resources import files

from PySide6.QtCore import QLoggingCategory
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from thundercup.bootstrap.composition import build_use_cases, build_window
from thundercup.bootstrap.settings import load_settings
from thundercup.domain.errors import ThunderCupError
from thundercup.infrastructure.logging.events import log_to_file
from thundercup.presentation.themes import tokens
from thundercup.presentation.themes.catalog import LIGHT
from thundercup.presentation.themes.palette import apply_theme
from thundercup.presentation.viewmodels.messages import message

ICON_FILE = "ThunderCup.ico"
# Identificador propio: sin él Windows agrupa la ventana bajo python.exe y muestra su icono.
APP_USER_MODEL_ID = "ThunderCup.ThunderCup.1"


def set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    import ctypes

    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)


def icon_path() -> str:
    resources = files("thundercup.presentation.resources")
    return str((resources / ICON_FILE).as_posix())  # type: ignore[attr-defined]


def configure_application(app: QApplication) -> None:
    # S09: el reproductor de Qt escribe la ruta del video en la salida de errores.
    QLoggingCategory.setFilterRules("qt.multimedia.*=false")
    app.setApplicationName("ThunderCup")
    app.setWindowIcon(QIcon(icon_path()))
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(tokens.SANS)
    app.setFont(font)
    # Claro hasta que se lea el tema recordado: así se ve también un aviso de arranque.
    apply_theme(app, LIGHT)


def main() -> int:
    set_windows_app_id()
    app = QApplication(sys.argv)
    configure_application(app)
    try:
        settings = load_settings()
        log_to_file(settings.data_dir / "registro" / "thundercup.log")
        use_cases = build_use_cases(settings)
        use_cases.workspaces.recover()
        window = build_window(use_cases, settings)
    except ThunderCupError as error:
        QMessageBox.critical(None, "ThunderCup", message(error.code))
        return 1
    window.show_placed()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
