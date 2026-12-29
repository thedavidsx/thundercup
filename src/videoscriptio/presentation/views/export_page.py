from __future__ import annotations

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QProgressBar,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from videoscriptio.application.exports.document import ExportFormat
from videoscriptio.presentation.components.copy_for_ai import CopyForAi
from videoscriptio.presentation.components.form import CheckBox
from videoscriptio.presentation.components.widgets import Card, Page, button, elide, label, line
from videoscriptio.presentation.themes import tokens
from videoscriptio.presentation.viewmodels.export import (
    FORMAT_ROWS,
    ExportState,
    ExportViewModel,
)
from videoscriptio.presentation.viewmodels.session import SessionViewModel

NAME_COLUMN = 170


class FormatRow(QWidget):
    """Casilla con el nombre del formato y, al lado, para qué sirve o por qué no está disponible."""

    def __init__(self, check: CheckBox, description: str = "", *, last: bool = False) -> None:
        super().__init__()
        self.check = check
        self.description = label(description, "muted", wrap=True)
        self.description.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        check.setMinimumWidth(NAME_COLUMN)
        row = QHBoxLayout()
        row.setSpacing(14)
        row.setContentsMargins(0, 10, 0, 10)
        row.addWidget(check)
        row.addWidget(self.description, 1)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addLayout(row)
        if not last:
            outer.addWidget(line())


class ExportPage(QWidget):
    """Etapa Exportar (referencia 05): qué se guarda, dónde y con qué resultado.

    El contenido se desplaza; la barra de acciones queda fija abajo para que Exportar, Cancelar
    y Abrir carpeta estén siempre a la vista, también en pantallas bajas.
    """

    review_requested = Signal()

    def __init__(self, session: SessionViewModel, export: ExportViewModel) -> None:
        super().__init__()
        self._session = session
        self._export = export
        self._shown_state: ExportState | None = None
        self.body = Page(tokens.NARROW_WIDTH, 40)
        column = self.body.column
        column.addWidget(label("Exportar resultados", "title"))
        column.addWidget(self._summary_card())
        self.ai = self._ai_card()
        column.addWidget(self.ai)
        self.empty = label("", "error", wrap=True)
        column.addWidget(self.empty)
        self.formats = self._formats_card()
        column.addWidget(self.formats)
        self.preview = self._preview_card()
        column.addWidget(self.preview)
        self.progress = self._progress_card()
        column.addWidget(self.progress)
        self.result = self._result_card()
        column.addWidget(self.result)
        column.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.body, 1)
        layout.addWidget(self._action_bar())
        self.setFocusProxy(self.body)
        export.changed.connect(self.refresh)
        session.changed.connect(self.refresh)
        self.refresh()

    # --- construcción

    def _summary_card(self) -> QWidget:
        card = Card()
        self.name = label("", "title")
        self.name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.meta = label("", "muted")
        self.counts = label("", "strong")
        text = QVBoxLayout()
        text.setSpacing(6)
        text.addWidget(self.name)
        text.addWidget(self.meta)
        row = QHBoxLayout()
        row.setSpacing(20)
        row.addLayout(text, 1)
        row.addWidget(self.counts)
        card.body.addLayout(row)
        return card

    def _ai_card(self) -> QWidget:
        card = Card(spacing=10)
        self.copy_ai = CopyForAi(lambda: self._export.text_for_ai)
        card.body.addWidget(label("Para una IA", "section"))
        card.body.addWidget(
            label(
                "Copia la transcripción en párrafos de frases completas, con el tiempo al "
                "comienzo de cada uno y sin imágenes, bajo un encabezado que dice qué es. El "
                "programa no la envía: tú eliges dónde pegarla.",
                "muted",
                wrap=True,
            )
        )
        card.body.addWidget(self.copy_ai)
        return card

    def _formats_card(self) -> QWidget:
        export = self._export
        card = Card()
        card.body.addWidget(label("Formatos de salida", "section"))
        card.body.addSpacing(6)
        self.rows: dict[ExportFormat, FormatRow] = {}
        for fmt, name, text in FORMAT_ROWS:
            check = CheckBox(name, strong=True)
            check.clicked.connect(lambda on, f=fmt: export.toggle(f, on))
            check.setAccessibleDescription(text)
            self.rows[fmt] = FormatRow(check, text)
            card.body.addWidget(self.rows[fmt])
        zip_check = CheckBox("Agrupar los archivos en un ZIP")
        zip_check.clicked.connect(lambda on: export.toggle(ExportFormat.ZIP, on))
        self.rows[ExportFormat.ZIP] = FormatRow(zip_check)
        times = CheckBox("Mostrar tiempos en los documentos")
        times.clicked.connect(export.set_times)
        times.setAccessibleDescription("Marca de tiempo en el texto y bajo cada imagen del PDF")
        self.times = times
        card.body.addWidget(self.rows[ExportFormat.ZIP])
        card.body.addWidget(FormatRow(times, last=True))
        return card

    def _preview_card(self) -> QWidget:
        card = Card(spacing=10)
        self.change_folder = button("Cambiar carpeta")
        self.change_folder.setAccessibleDescription("Elige otra carpeta de destino")
        self.change_folder.clicked.connect(self._choose_folder)
        self.destination = label("", "muted", wrap=True)
        self.destination.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.destination.setAccessibleName("Carpeta final")
        self.items = label("", "body", wrap=True)
        self.items.setAccessibleName("Archivos que se guardarán")
        self.notes = QVBoxLayout()
        self.notes.setSpacing(10)
        self.note_labels: list[QWidget] = []
        head = QHBoxLayout()
        head.addWidget(label("Lo que se guardará", "section"), 1)
        head.addWidget(self.change_folder)
        card.body.addLayout(head)
        card.body.addWidget(self.destination)
        card.body.addWidget(self.items)
        card.body.addLayout(self.notes)
        return card

    def _progress_card(self) -> QWidget:
        card = Card(spacing=14)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)  # el avance no se puede medir: indicador indeterminado
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.bar.setAccessibleName("Avance de la exportación")
        self.status = label("", "muted", wrap=True)
        card.body.addWidget(label("Exportando", "section"))
        card.body.addWidget(self.bar)
        card.body.addWidget(self.status)
        return card

    def _result_card(self) -> QWidget:
        card = Card(spacing=12)
        self.result_heading = label("", "section")
        self.result_text = label("", "body", wrap=True)
        self.result_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        card.body.addWidget(self.result_heading)
        card.body.addWidget(self.result_text)
        return card

    def _action_bar(self) -> QWidget:
        content = QWidget()
        content.setMaximumWidth(tokens.NARROW_WIDTH)
        content.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        content_row = self._actions()
        content_row.setContentsMargins(0, 0, 0, 0)
        content.setLayout(content_row)
        bar = QFrame()
        bar.setObjectName("actionBar")
        outer = QHBoxLayout(bar)
        outer.setContentsMargins(24, 12, 24, 12)  # los mismos márgenes que el contenido
        outer.addStretch(0)
        outer.addWidget(content, 1000)
        outer.addStretch(0)
        return bar

    def _actions(self) -> QHBoxLayout:
        export = self._export
        self.back = button("Volver a revisar")
        self.back.clicked.connect(self.review_requested)
        self.change_selection = button("Cambiar la selección")
        self.change_selection.clicked.connect(export.back_to_form)
        self.cancel = button("Cancelar")
        self.cancel.clicked.connect(export.cancel)
        self.retry = button("Reintentar", "primary")
        self.retry.clicked.connect(export.retry)
        self.open_folder = button("Abrir carpeta", "primary")
        self.open_folder.clicked.connect(self._open_folder)
        self.new_video = button("Nuevo video")
        self.new_video.clicked.connect(export.new_video_requested)
        self.start = button("  Exportar", "primary", "export")
        self.start.setToolTip("Guardar los archivos elegidos")
        self.start.clicked.connect(export.export)
        row = QHBoxLayout()
        row.setSpacing(12)
        for widget in (self.back, self.change_selection, self.cancel, self.new_video):
            row.addWidget(widget)
        row.addStretch(1)
        for widget in (self.retry, self.open_folder, self.start):
            row.addWidget(widget)
        return row

    # --- reacciones

    def refresh(self) -> None:
        export, media = self._export, self._session.media
        state = export.state
        form = state is ExportState.IDLE
        done = state in (ExportState.DONE, ExportState.PARTIAL, ExportState.FAILED)
        self.name.setText(elide(self.name, media.name) if media else "")
        self.name.setToolTip(media.name if media else "")
        self.meta.setText(self._session.summary)
        self.counts.setText(export.counts)
        self.empty.setText(export.problem)
        self.empty.setVisible(bool(export.problem))
        self.ai.setVisible(form and export.summary is not None and export.summary.segments > 0)
        self.copy_ai.refresh()
        self.formats.setVisible(form and export.summary is not None)
        self.preview.setVisible(form and export.summary is not None)
        self.progress.setVisible(export.running)
        self.status.setText(export.status)
        self.result.setVisible(done or (export.cancelled and form))
        self._show_formats()
        self._show_preview()
        self._show_result()
        self.start.setVisible(form)
        self.start.setEnabled(export.can_export)
        self.cancel.setVisible(export.running)
        self.cancel.setEnabled(state is ExportState.EXPORTING)
        self.back.setVisible(not export.running)
        self.change_selection.setVisible(state is ExportState.FAILED)
        self.retry.setVisible(state in (ExportState.PARTIAL, ExportState.FAILED))
        self.open_folder.setVisible(export.result is not None)
        self.new_video.setVisible(state in (ExportState.DONE, ExportState.PARTIAL))
        if state is not self._shown_state:
            # Al cambiar de situación el foco pasa a lo que se puede hacer ahora.
            self._shown_state = state
            target = {
                ExportState.EXPORTING: self.cancel,
                ExportState.DONE: self.open_folder,
                ExportState.PARTIAL: self.retry,
                ExportState.FAILED: self.retry,
            }.get(state)
            if target is not None:
                target.setFocus()

    def _show_formats(self) -> None:
        export = self._export
        for fmt, _name, _text in FORMAT_ROWS:
            row = self.rows[fmt]
            enabled = export.available(fmt)
            row.check.setChecked(export.checked(fmt))
            row.check.setEnabled(enabled)
            row.description.setText(export.description(fmt))
        zip_row = self.rows[ExportFormat.ZIP]
        zip_row.check.setChecked(export.checked(ExportFormat.ZIP))
        zip_row.check.setEnabled(export.zip_enabled)
        zip_row.description.setText("" if export.zip_enabled else "Elige al menos un formato.")
        self.times.setChecked(export.show_times)

    def _show_preview(self) -> None:
        export = self._export
        self.destination.setText(export.folder_line)
        self.items.setText("\n".join(export.preview_lines) or "No hay formatos elegidos.")
        for widget in self.note_labels:
            self.notes.removeWidget(widget)
            widget.deleteLater()
        self.note_labels = []
        for text in export.notices:
            note = label(text, "note", wrap=True)
            self.notes.addWidget(note)
            self.note_labels.append(note)

    def _show_result(self) -> None:
        export = self._export
        headings = {
            ExportState.DONE: "Exportación terminada",
            ExportState.PARTIAL: "Se guardó solo una parte",
            ExportState.FAILED: "No se pudo exportar",
        }
        self.result_heading.setText(
            headings.get(export.state, "Exportación cancelada" if export.cancelled else "")
        )
        self.result_text.setText(
            export.outcome or ("No se guardó nada." if export.cancelled else "")
        )

    def _choose_folder(self) -> None:
        start = self._export.destination
        self._export.choose_destination(
            QFileDialog.getExistingDirectory(self, "Elegir carpeta de destino", start)
        )

    def _open_folder(self) -> None:
        result = self._export.result
        if result is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(result.folder))
