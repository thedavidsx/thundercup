from __future__ import annotations

from enum import Enum, auto
from pathlib import PurePath

from PySide6.QtCore import QObject, Signal

from videoscriptio.application.exports.document import ExportFormat, ExportOptions, WarningKind
from videoscriptio.application.exports.export_document import ExportDocumentUseCase, ExportResult
from videoscriptio.application.exports.preview import ExportSummary, NoticeKind, summarize
from videoscriptio.application.ports.exports import FolderPlan
from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.presentation.viewmodels.background import BackgroundTasks, Task
from videoscriptio.presentation.viewmodels.configure import ConfigureViewModel
from videoscriptio.presentation.viewmodels.messages import message
from videoscriptio.presentation.viewmodels.processing import ProcessingViewModel, plural
from videoscriptio.presentation.viewmodels.review import ReviewViewModel
from videoscriptio.presentation.viewmodels.session import SessionViewModel

# (formato, nombre, descripción) en el orden de la referencia 05.
FORMAT_ROWS: tuple[tuple[ExportFormat, str, str], ...] = (
    (ExportFormat.PDF, "PDF", "Documento para compartir"),
    (ExportFormat.MARKDOWN, "Markdown", "Texto con imágenes relativas"),
    (ExportFormat.TXT, "TXT", "Texto plano"),
    (ExportFormat.SRT, "SRT", "Subtítulos sincronizados"),
    (ExportFormat.PNG, "PNG", "Imágenes individuales"),
)
FORMAT_NAMES = {fmt: name for fmt, name, _ in FORMAT_ROWS} | {ExportFormat.ZIP: "ZIP"}
NEEDS_TEXT = (ExportFormat.MARKDOWN, ExportFormat.TXT, ExportFormat.SRT)
# TC-001: con cuáles queda guardado el texto y con cuáles las imágenes.
SAVES_TEXT = frozenset({ExportFormat.PDF, *NEEDS_TEXT})
SAVES_IMAGES = frozenset({ExportFormat.PDF, ExportFormat.PNG})
DEFAULT_FORMATS = frozenset(
    {ExportFormat.PDF, ExportFormat.MARKDOWN, ExportFormat.PNG, ExportFormat.ZIP}
)
MARKDOWN_WITHOUT_IMAGES = (
    "Markdown sin PNG: el texto se guardará sin imágenes. Marca PNG para incluirlas."
)
GLYPH_NOTICE = "El PDF no tiene estos caracteres en su tipografía y los reemplazó por «?»: {detail}"


class ExportState(Enum):
    IDLE = auto()
    EXPORTING = auto()
    CANCELLING = auto()
    DONE = auto()
    PARTIAL = auto()
    FAILED = auto()


class ExportViewModel(QObject):
    changed = Signal()
    finished = Signal()
    new_video_requested = Signal()

    def __init__(
        self,
        tasks: BackgroundTasks,
        session: SessionViewModel,
        processing: ProcessingViewModel,
        review: ReviewViewModel,
        configure: ConfigureViewModel,
        export_document: ExportDocumentUseCase,
    ) -> None:
        super().__init__()
        self._tasks = tasks
        self._session = session
        self._processing = processing
        self._review = review
        self._configure = configure
        self._export = export_document
        self._locating: Task | None = None
        self._cancellation = CancellationSource()
        self._chosen = {fmt: fmt in DEFAULT_FORMATS for fmt in FORMAT_NAMES}
        self.show_times = True
        self.state = ExportState.IDLE
        self.summary: ExportSummary | None = None
        self.problem = ""  # por qué no hay nada que exportar
        self.plan: FolderPlan | None = None
        self.plan_error = ""
        self.result: ExportResult | None = None
        self.error = ""
        self.cancelled = False
        session.replaced.connect(self._new_video)

    # --- datos para la vista

    @property
    def running(self) -> bool:
        return self.state in (ExportState.EXPORTING, ExportState.CANCELLING)

    @property
    def title(self) -> str:
        media = self._session.media
        return PurePath(media.name).stem if media else ""

    @property
    def duration_ms(self) -> int:
        media = self._session.media
        return media.duration_ms if media else 0

    @property
    def destination(self) -> str:
        return str(self._configure.output_dir)

    @property
    def text_for_ai(self) -> str:
        return self._review.text_for_ai

    @property
    def counts(self) -> str:
        if self.summary is None:
            return ""
        parts = [
            plural(self.summary.segments, "segmento", "segmentos"),
            plural(self.summary.captures, "captura", "capturas"),
        ]
        return " · ".join(part for part in parts if part)

    def available(self, export_format: ExportFormat) -> bool:
        return self.summary is not None and export_format in self.summary.available

    def checked(self, export_format: ExportFormat) -> bool:
        return export_format in self.selected

    @property
    def selected(self) -> frozenset[ExportFormat]:
        """Lo elegido que de verdad se puede guardar. Un ZIP solo no tiene qué empaquetar."""
        others: set[ExportFormat] = {
            fmt
            for fmt, on in self._chosen.items()
            if on and fmt is not ExportFormat.ZIP and self.available(fmt)
        }
        if others and self._chosen[ExportFormat.ZIP]:
            others.add(ExportFormat.ZIP)
        return frozenset(others)

    @property
    def zip_enabled(self) -> bool:
        return any(self.checked(fmt) for fmt, _name, _text in FORMAT_ROWS)

    def reason_unavailable(self, export_format: ExportFormat) -> str:
        if self.available(export_format) or self.summary is None:
            return ""
        if export_format in NEEDS_TEXT:
            return "No hay texto para guardar."
        return "No hay imágenes incluidas."

    def description(self, export_format: ExportFormat) -> str:
        text = {fmt: text for fmt, _name, text in FORMAT_ROWS}.get(export_format, "")
        if not self.available(export_format):
            return self.reason_unavailable(export_format)
        if (
            export_format is ExportFormat.MARKDOWN
            and NoticeKind.MARKDOWN_WITHOUT_IMAGES in self._kinds()
        ):
            return "Texto sin imágenes (marca PNG para incluirlas)"
        return text

    @property
    def options(self) -> ExportOptions | None:
        return ExportOptions(self.selected, self.show_times) if self.selected else None

    @property
    def preview_lines(self) -> tuple[str, ...]:
        """Lo que quedará dentro de la carpeta, en el orden de la pantalla."""
        if self.summary is None:
            return ()
        lines = []
        for item in self.summary.items(self.selected):
            if item.format is ExportFormat.PNG:
                lines.append(f"{item.path}  ·  {plural(item.count, 'imagen', 'imágenes')} PNG")
            elif item.format is ExportFormat.ZIP:
                lines.append(f"{item.path}  ·  todo lo anterior en un solo archivo")
            else:
                lines.append(item.path)
        return tuple(lines)

    @property
    def folder_line(self) -> str:
        if self.plan is None:
            return self.plan_error
        return self.plan.folder

    @property
    def notices(self) -> tuple[str, ...]:
        """Avisos de antes de escribir: lo que podría sorprender."""
        notes: list[str] = []
        if self._configure.output_warning:  # aquí también se puede cambiar de carpeta
            notes.append(self._configure.output_warning)
        if NoticeKind.MARKDOWN_WITHOUT_IMAGES in self._kinds():
            notes.append(MARKDOWN_WITHOUT_IMAGES)
        if self.plan and self.summary:
            if self.plan.renamed:
                notes.append(
                    f"Ya existe «{self.summary.document.name}» en esa carpeta. "
                    f"Se guardará como «{self.plan.folder_name}» y no se reemplaza nada."
                )
            if self.plan.creates_destination:
                notes.append("La carpeta de destino todavía no existe. Se creará al exportar.")
        return tuple(notes)

    @property
    def can_export(self) -> bool:
        return (
            self.state is ExportState.IDLE
            and self.options is not None
            and self.plan is not None
            and self._processing.workspace is not None
        )

    @property
    def outcome(self) -> str:
        """Qué se guardó, qué no y qué avisos dejó. Para después de exportar."""
        lines: list[str] = []
        if self.result:
            saved = ", ".join(FORMAT_NAMES[fmt] for fmt in _in_order(self.result.published))
            lines.append(f"Se guardó en «{self.result.folder_name}»: {saved}.")
            for failure in self.result.failed:
                lines.append(
                    f"No se pudo guardar {FORMAT_NAMES[failure.format]}: {message(failure.code)}"
                )
            if self.result.partial:
                lines.append(
                    "Reintentar guarda todo de nuevo en una carpeta nueva. "
                    "La carpeta que ya está guardada no se toca."
                )
            for warning in self.result.warnings:
                if warning.kind is WarningKind.MISSING_GLYPHS:
                    lines.append(GLYPH_NOTICE.format(detail=warning.detail))
        if self.error:
            lines.append(self.error)
        return "\n".join(lines)

    @property
    def status(self) -> str:
        if self.state is ExportState.CANCELLING:
            return "Cancelando y liberando recursos…"
        return "Guardando los archivos. Puedes cancelar en cualquier momento."

    # --- acciones

    def prepare(self) -> None:
        """Al entrar a la etapa: lo ya exportado se olvida y se lee de nuevo la revisión."""
        if self.running:
            return
        self.state, self.result, self.error, self.cancelled = ExportState.IDLE, None, "", False
        self.refresh()

    def refresh(self) -> None:
        review = self._review.review
        self.problem = ""
        try:
            self.summary = summarize(
                self.title, review.segments, review.captures, self.show_times, self.duration_ms
            )
        except VideoScriptioError as error:
            self.summary, self.problem = None, message(error.code)
        self.changed.emit()
        self._locate()

    def toggle(self, export_format: ExportFormat, on: bool) -> None:
        if self.available(export_format):
            self._chosen[export_format] = on
            self.changed.emit()

    def set_times(self, on: bool) -> None:
        self.show_times = on
        self.changed.emit()

    def choose_destination(self, folder: str) -> None:
        if folder:
            self._configure.choose_output(folder)
            self.refresh()

    def export(self) -> None:
        options, workspace = self.options, self._processing.workspace
        if not self.can_export or options is None or workspace is None:
            return
        review = self._review.review
        # Copia congelada: lo que se corrija después no entra en esta exportación.
        segments, captures = tuple(review.segments), tuple(review.captures)
        title, destination, duration_ms = self.title, self.destination, self.duration_ms
        cancellation = self._cancellation = CancellationSource()
        self.state, self.result, self.error, self.cancelled = (
            ExportState.EXPORTING, None, "", False,
        )  # fmt: skip
        self.changed.emit()

        def work() -> ExportResult:
            return self._export.execute(
                title, segments, captures, options, destination, workspace, cancellation,
                job=workspace.id, duration_ms=duration_ms,
            )  # fmt: skip

        def done(result: ExportResult) -> None:
            if cancellation is not self._cancellation:
                return
            self.result = result
            self.state = ExportState.PARTIAL if result.partial else ExportState.DONE
            self._mark_saved(result)
            if review.captures != captures:  # llegó una captura después de congelar
                self._session.mark_changed(text=False)
            self._settle()

        def failed(code: ErrorCode) -> None:
            if cancellation is not self._cancellation:
                return
            if code is ErrorCode.CANCELLED:
                self.state, self.cancelled = ExportState.IDLE, True
            else:
                self.state, self.error = ExportState.FAILED, (f"No se guardó nada. {message(code)}")
            self._settle()

        self._tasks.submit(work, done, failed)

    def cancel(self) -> None:
        if self.state is ExportState.EXPORTING:
            self.state = ExportState.CANCELLING
            self._cancellation.request()
            self.changed.emit()

    def retry(self) -> None:
        """Repite toda la selección en una carpeta nueva: lo ya guardado no se toca."""
        if self.state in (ExportState.PARTIAL, ExportState.FAILED):
            self.state, self.result, self.error = ExportState.IDLE, None, ""
            self.export()

    def back_to_form(self) -> None:
        self.state, self.result, self.error, self.cancelled = ExportState.IDLE, None, "", False
        self.refresh()

    # --- internos

    def _mark_saved(self, result: ExportResult) -> None:
        """Cuenta lo que de verdad salió: guardar el texto no da por guardadas las imágenes."""
        published = frozenset(result.published)
        self._session.mark_saved(
            text=bool(published & SAVES_TEXT),
            captures=bool(published & SAVES_IMAGES),
        )

    def _kinds(self) -> tuple[NoticeKind, ...]:
        return self.summary.notices(self.selected) if self.summary else ()

    def _settle(self) -> None:
        self.changed.emit()
        self.finished.emit()
        if self.state is ExportState.IDLE:
            self.refresh()  # lo que quedó libre o se creó cambia el nombre que se usaría

    def _locate(self) -> None:
        """El nombre final se consulta fuera del hilo gráfico: el destino puede estar lento."""
        if self._locating:
            self._locating.abandon()
            self._locating = None
        self.plan, self.plan_error = None, ""
        if self.summary is None:
            return
        title, destination = self.title, self.destination
        self._locating = self._tasks.submit(
            lambda: self._export.locate(title, destination), self._located, self._not_located
        )

    def _located(self, plan: FolderPlan) -> None:
        self.plan, self.plan_error = plan, ""
        self.changed.emit()

    def _not_located(self, code: ErrorCode) -> None:
        self.plan, self.plan_error = None, message(code)
        self.changed.emit()

    def _new_video(self) -> None:
        self._cancellation.request()
        self._cancellation = CancellationSource()  # lo que llegue de la exportación vieja se ignora
        if self._locating:
            self._locating.abandon()
        self.state, self.result, self.error, self.cancelled = ExportState.IDLE, None, "", False
        self.summary, self.plan, self.plan_error, self.problem = None, None, "", ""
        self._chosen = {fmt: fmt in DEFAULT_FORMATS for fmt in FORMAT_NAMES}
        self.show_times = True
        self.changed.emit()


def _in_order(formats: tuple[ExportFormat, ...]) -> list[ExportFormat]:
    order = [fmt for fmt, _n, _d in FORMAT_ROWS] + [ExportFormat.ZIP]
    return [fmt for fmt in order if fmt in formats]
