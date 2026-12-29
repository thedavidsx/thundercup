"""Exporta una selección congelada: todo se publica completo o no se publica."""

from __future__ import annotations

import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from videoscriptio.application.exports.document import (
    ExportDocument,
    ExportFormat,
    ExportOptions,
    ExportWarning,
    build_document,
)
from videoscriptio.application.exports.names import safe_name
from videoscriptio.application.ports.exports import (
    Exporter,
    FolderPlan,
    ImageSource,
    ManifestEntry,
    OutputFolder,
    StagedExport,
)
from videoscriptio.application.ports.jobs import Cancellation, JobJournal
from videoscriptio.domain.captures import Capture
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.segments import Segment, clean_text

# Las imágenes primero: lo demás solo las enlaza si se publicaron.
# El ZIP va al final: empaqueta exactamente lo que quedó escrito.
_ORDER = (
    ExportFormat.PNG,
    ExportFormat.TXT,
    ExportFormat.SRT,
    ExportFormat.MARKDOWN,
    ExportFormat.PDF,
    ExportFormat.ZIP,
)


@dataclass(frozen=True, slots=True)
class FormatFailure:
    format: ExportFormat
    code: ErrorCode


@dataclass(frozen=True, slots=True)
class ExportResult:
    """`folder` es la ruta real para abrirla; el manifiesto solo trae rutas relativas."""

    folder_name: str
    folder: str = field(repr=False)
    published: tuple[ExportFormat, ...]
    failed: tuple[FormatFailure, ...]
    manifest: tuple[ManifestEntry, ...]
    warnings: tuple[ExportWarning, ...] = ()

    @property
    def partial(self) -> bool:
        return bool(self.failed)


class ExportFailedError(VideoScriptioError):
    """Ningún formato se pudo escribir y no quedó nada en el destino."""

    def __init__(self, failures: tuple[FormatFailure, ...]) -> None:
        super().__init__(failures[0].code)
        self.failures = failures


class _Interruptible:
    """Cada imagen que se lee es un punto donde cancelar: el PNG y el PDF las leen una a una."""

    def __init__(self, images: ImageSource, cancellation: Cancellation | None) -> None:
        self._images = images
        self._cancellation = cancellation

    def read(self, name: str) -> bytes:
        if self._cancellation is not None:
            self._cancellation.check()
        return self._images.read(name)

    def write(self, name: str, content: bytes) -> None:
        self._images.write(name, content)

    def path(self, name: str) -> str:
        return self._images.path(name)

    def remove(self, name: str) -> None:
        self._images.remove(name)


class ExportDocumentUseCase:
    """Deja constancia en el diario solo de identificadores opacos, códigos y tiempos (S09)."""

    def __init__(
        self,
        exporters: Mapping[ExportFormat, Exporter],
        folder: OutputFolder,
        journal: JobJournal | None = None,
    ) -> None:
        self._exporters = exporters
        self._folder = folder
        self._journal = journal

    def locate(self, title: str, destination: str) -> FolderPlan:
        """Dónde quedaría la carpeta ahora: nombre final, conflictos y si el destino se creará."""
        return self._folder.plan(destination, safe_name(clean_text(title)))

    def execute(
        self,
        title: str,
        segments: Sequence[Segment],
        captures: Sequence[Capture],
        options: ExportOptions,
        destination: str,
        images: ImageSource,
        cancellation: Cancellation | None = None,
        job: str = "",
        duration_ms: int = 0,
    ) -> ExportResult:
        """Si se cancela entre formatos o entre imágenes, no se publica nada."""
        started = time.monotonic()

        def record(event: str, code: str = "") -> None:
            if self._journal is not None:
                elapsed = round((time.monotonic() - started) * 1000)
                self._journal.record(event, job=job, code=code, elapsed_ms=elapsed)

        record("export_started")
        try:
            result = self._run(
                title, segments, captures, options, destination, images, cancellation, duration_ms
            )
        except ExportFailedError as error:
            for failure in error.failures:
                record("export_format_failed", failure.code)
            record("export_ended", error.code)
            raise
        except VideoScriptioError as error:
            record("export_ended", error.code)
            raise
        except BaseException:
            record("export_ended", ErrorCode.UNEXPECTED)
            raise
        for failure in result.failed:
            record("export_format_failed", failure.code)
        record("export_ended", "partial" if result.partial else "ok")
        return result

    def _run(
        self,
        title: str,
        segments: Sequence[Segment],
        captures: Sequence[Capture],
        options: ExportOptions,
        destination: str,
        images: ImageSource,
        cancellation: Cancellation | None,
        duration_ms: int,
    ) -> ExportResult:
        # Se congela antes de escribir: lo que la persona corrija después no entra.
        document = build_document(title, segments, captures, options.show_times, duration_ms)
        staged = self._folder.stage(destination, document.name)
        try:
            published, failed, warnings = self._write(
                document, options, _Interruptible(images, cancellation), staged, cancellation
            )
            if not published:
                raise ExportFailedError(tuple(failed))
            if cancellation is not None:
                cancellation.check()
            done = staged.publish()
        except BaseException:
            staged.discard()
            raise
        return ExportResult(
            done.folder_name, done.folder, published, tuple(failed), done.manifest, tuple(warnings)
        )

    def _write(
        self,
        document: ExportDocument,
        options: ExportOptions,
        images: ImageSource,
        staged: StagedExport,
        cancellation: Cancellation | None,
    ) -> tuple[tuple[ExportFormat, ...], list[FormatFailure], list[ExportWarning]]:
        published: list[ExportFormat] = []
        failed: list[FormatFailure] = []
        warnings: list[ExportWarning] = []
        with_images = ExportFormat.PNG in options.formats  # sin PNG no hay a qué enlazar
        for export_format in _ORDER:
            if export_format not in options.formats:
                continue
            if cancellation is not None:
                cancellation.check()
            exporter = self._exporters[export_format]
            mark = staged.mark()
            # El PDF lleva sus imágenes dentro: no depende de que se publiquen los PNG.
            whole = with_images or export_format is ExportFormat.PDF
            target = document if whole else document.without_images()
            try:
                notes = exporter.export(target, images, staged)
            except VideoScriptioError as error:
                if error.code is ErrorCode.CANCELLED:
                    raise  # no es un fallo del formato: se cancela todo
                code = error.code
            except OSError:
                code = ErrorCode.DESTINATION_NOT_WRITABLE
            else:
                published.append(export_format)
                warnings.extend(notes or ())
                continue
            staged.rollback(mark)
            failed.append(FormatFailure(export_format, code))
            if export_format is ExportFormat.PNG:
                with_images = False
        return tuple(published), failed, warnings
