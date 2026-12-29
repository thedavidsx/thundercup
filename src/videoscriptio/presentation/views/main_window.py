from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QGuiApplication, QKeySequence, QResizeEvent, QShortcut
from PySide6.QtWidgets import QMainWindow, QMessageBox, QStackedWidget, QVBoxLayout, QWidget

from videoscriptio.application.ports.storage import WindowMemory
from videoscriptio.presentation.components.header import Header
from videoscriptio.presentation.components.lost_corrections import LostCorrections
from videoscriptio.presentation.components.player import VideoPlayer
from videoscriptio.presentation.components.theme_picker import ThemePicker
from videoscriptio.presentation.viewmodels.background import BackgroundTasks
from videoscriptio.presentation.viewmodels.configure import ConfigureViewModel
from videoscriptio.presentation.viewmodels.export import ExportViewModel
from videoscriptio.presentation.viewmodels.processing import ProcessingViewModel, State
from videoscriptio.presentation.viewmodels.review import ReviewViewModel
from videoscriptio.presentation.viewmodels.session import SessionViewModel
from videoscriptio.presentation.viewmodels.theme import ThemeViewModel
from videoscriptio.presentation.views.configure_page import ConfigurePage
from videoscriptio.presentation.views.export_page import ExportPage
from videoscriptio.presentation.views.import_page import ImportPage
from videoscriptio.presentation.views.processing_page import ProcessingPage
from videoscriptio.presentation.views.review_page import ReviewPage
from videoscriptio.presentation.views.window_placement import Placement, place

IMPORT, CONFIGURE, REVIEW, EXPORT = 0, 1, 2, 3


class MainWindow(QMainWindow):
    def __init__(
        self,
        tasks: BackgroundTasks,
        session: SessionViewModel,
        configure: ConfigureViewModel,
        processing: ProcessingViewModel,
        review: ReviewViewModel,
        export: ExportViewModel,
        themes: ThemeViewModel,
        memory: WindowMemory | None = None,
    ) -> None:
        super().__init__()
        self._memory = memory
        self._tasks = tasks
        self.session = session
        self.configure = configure
        self.processing = processing
        self.review = review
        self.export = export
        self.themes = themes
        self._closing = False
        self.player = VideoPlayer(self)
        self.setWindowTitle("VideoScriptio")
        self.resize(1440, 960)
        self.setMinimumSize(720, 480)
        self.header = Header()
        self.stages = QStackedWidget()
        self.import_page = ImportPage(session)
        self.configure_page = ConfigurePage(session, configure, self.player)
        self.processing_page = ProcessingPage(session, processing)
        self.configure_stage = QStackedWidget()
        self.configure_stage.addWidget(self.configure_page)
        self.configure_stage.addWidget(self.processing_page)
        self.stages.addWidget(self.import_page)
        self.stages.addWidget(self.configure_stage)
        self.review_page = ReviewPage(session, review, self.player)
        self.stages.addWidget(self.review_page)
        self.export_page = ExportPage(session, export)
        self.stages.addWidget(self.export_page)
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.header)
        layout.addWidget(self.stages, 1)
        self.setCentralWidget(host)
        self.theme_picker = ThemePicker(themes, self.header.theme_button, self)
        QShortcut(QKeySequence("Ctrl+K"), self, self.theme_picker.open)
        self.header.stage_requested.connect(self.show_stage)
        self.configure_page.change_video_requested.connect(lambda: self.show_stage(IMPORT))
        self.configure_page.start_requested.connect(self._start)
        self.processing_page.back_requested.connect(self._back_to_options)
        self.processing_page.review_requested.connect(lambda: self.show_stage(REVIEW))
        self.processing_page.retry_requested.connect(self._retry)
        self.review_page.configure_requested.connect(self._configure_again)
        self.review_page.export_requested.connect(lambda: self.show_stage(EXPORT))
        self.export_page.review_requested.connect(lambda: self.show_stage(REVIEW))
        export.new_video_requested.connect(lambda: self.show_stage(IMPORT))
        export.finished.connect(self._export_finished)
        export.changed.connect(self._refresh_header)
        processing.finished.connect(self._processing_finished)
        session.replaced.connect(self._video_replaced)
        session.replace_confirmation_needed.connect(self._confirm_replace)

    def show_placed(self) -> None:
        """Abre la ventana donde corresponde: lo recordado o 1440 × 960 ajustado a la pantalla."""
        screens = QGuiApplication.screens()
        primary = QGuiApplication.primaryScreen()
        ordered = sorted(screens, key=lambda screen: screen is not primary)
        areas = [screen.availableGeometry() for screen in ordered]
        if not areas:  # sin pantallas (entornos sin interfaz): lo que haya
            self.show()
            return
        saved = Placement.decode(self._memory.recall()) if self._memory else None
        placement = place(saved, areas)
        self.resize(placement.width, placement.height)
        self.move(placement.x, placement.y)
        if placement.maximized:
            self.showMaximized()
        else:
            self.show()

    def _remember_placement(self) -> None:
        if self._memory is None:
            return
        inner, frame = self.geometry(), self.frameGeometry()
        if self.isMaximized():  # lo que importa es a lo que vuelve al restaurar
            inner = self.normalGeometry()
        x, y = (
            inner.x() - (self.geometry().x() - frame.x()),
            inner.y() - (self.geometry().y() - frame.y()),
        )
        placement = Placement(x, y, inner.width(), inner.height(), self.isMaximized())
        self._memory.remember(placement.encode())

    def reachable(self) -> set[int]:
        if self.export.running:
            return {EXPORT}  # lo que se exporta es una copia congelada: nada cambia mientras tanto
        if self.processing.running:
            return {CONFIGURE}  # primero se cancela o se espera
        stages = {IMPORT}
        if self.session.media:
            stages.add(CONFIGURE)
        if self.processing.reviewable:
            stages.update((REVIEW, EXPORT))
        return stages

    def show_stage(self, stage: int) -> None:
        if stage in self.reachable():
            if stage != self.stages.currentIndex():
                self.player.pause()
                if stage == EXPORT:
                    self.export.prepare()
            self.stages.setCurrentIndex(stage)
            # Sin esto el foco queda en un control de la etapa anterior.
            if page := self.stages.currentWidget():
                page.setFocus()
        self.header.set_stage(self.stages.currentIndex(), self.reachable())

    def _video_replaced(self) -> None:
        self.configure_page.surface.clear()
        self._back_to_options()
        if self.session.media:
            self.player.load(self.session.media)
        self.show_stage(CONFIGURE)

    def _start(self) -> None:
        if not self._may_discard("¿Procesar de nuevo?", "Procesar de nuevo"):
            return
        self.session.mark_saved()
        self.player.pause()
        self.processing.start(self.configure.options)
        self.configure_stage.setCurrentWidget(self.processing_page)
        self.show_stage(CONFIGURE)

    def _retry(self) -> None:
        # Transcribir de nuevo es lo único del reintento que puede dejar fuera una corrección.
        if (
            self.processing.retry_transcribes
            and self.review.review.corrected
            and not self.ask(
                "¿Reintentar la transcripción?",
                "El texto se transcribe de nuevo. Tus correcciones se conservan donde la frase "
                "no cambie; las demás se mostrarán al terminar.",
                "Reintentar",
            )
        ):
            return
        self.processing.retry()

    def _back_to_options(self) -> None:
        self.configure_stage.setCurrentWidget(self.configure_page)

    def _processing_finished(self) -> None:
        if self._closing:
            self.close()
            return
        self.review.load()
        if self.processing.state is State.DONE:
            self._back_to_options()
            self.show_stage(REVIEW)
        else:
            self.show_stage(CONFIGURE)
        self._show_lost_corrections()

    def _show_lost_corrections(self) -> None:
        review = self.review.review
        if not review.lost:
            return
        box = LostCorrections(len(review.lost), self.review.lost_text, self)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        box.finished.connect(lambda _result: review.dismiss_lost())  # recién al cerrarlo
        box.open()

    def _export_finished(self) -> None:
        if self._closing:
            self.close()

    def _refresh_header(self) -> None:
        self.header.set_stage(self.stages.currentIndex(), self.reachable())

    def _configure_again(self) -> None:
        self._back_to_options()
        self.show_stage(CONFIGURE)

    def _confirm_replace(self, source: str) -> None:
        if self._may_discard("¿Reemplazar el video?", "Reemplazar"):
            self.session.open(source, confirmed=True)

    def _losses(self) -> str:
        """Qué se perdería. Nombra las partes, nunca el contenido de la grabación."""
        parts = (
            (self.session.unsaved_text, "el texto"),
            (self.session.unsaved_captures, "las capturas"),
        )
        lost = " y ".join(name for pending, name in parts if pending)
        return f"Se perderá lo que no has exportado: {lost}." if lost else ""

    def _may_discard(self, title: str, accept: str) -> bool:
        """Sin nada pendiente no se pregunta."""
        return not self.session.has_unsaved_changes or self.ask(title, self._losses(), accept)

    def ask(self, title: str, detail: str, accept: str) -> bool:
        box = QMessageBox(QMessageBox.Icon.Warning, "VideoScriptio", title, parent=self)
        box.setInformativeText(detail)
        yes = box.addButton(accept, QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole))
        box.exec()
        return box.clickedButton() is yes

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.header.fit(event.size().width())

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.export.running:
            event.ignore()
            if not self._closing and self.ask(
                "Hay una exportación en curso",
                f"Si cierras ahora, se cancelará y no se guardará nada. {self._losses()}".rstrip(),
                "Cancelar y cerrar",
            ):
                self._closing = True
                self.export.cancel()
                if not self.export.running:  # terminó mientras se preguntaba
                    self.close()
            return
        if self.processing.running:
            event.ignore()
            if not self._closing and self.ask(
                "Hay un proceso en curso",
                "Si cierras ahora, se cancelará y se perderá lo obtenido que no hayas exportado.",
                "Cancelar y cerrar",
            ):
                self._closing = True
                self.processing.cancel()
                if not self.processing.running:  # terminó mientras se preguntaba
                    self.close()
            return
        # `_closing` ya trae el permiso: la pregunta anterior dijo lo que se perdía.
        if not self._closing and not self._may_discard(
            "Hay trabajo sin exportar", "Cerrar sin exportar"
        ):
            event.ignore()
            return
        self.player.unload()
        self.review.close()
        self.configure.model.cancel()
        self._tasks.wait()
        self.processing.discard()
        self._remember_placement()
        event.accept()
