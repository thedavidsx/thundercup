"""Raíz de composición: el único módulo que une casos de uso con adaptadores concretos."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtWidgets import QApplication

from videoscriptio.application.captures.add_capture import AddCapture
from videoscriptio.application.captures.extract_captures import ExtractCaptures
from videoscriptio.application.captures.store_capture import StoreCapture
from videoscriptio.application.exports.document import ExportFormat
from videoscriptio.application.exports.export_document import ExportDocumentUseCase
from videoscriptio.application.ports.workspace import WorkspaceProvider
from videoscriptio.application.synchronization.process_video import ProcessVideo
from videoscriptio.application.transcription.manage_model import ManageSpeechModel
from videoscriptio.application.transcription.transcribe_video import TranscribeVideo
from videoscriptio.application.video.open_video import OpenVideo
from videoscriptio.application.video.read_waveform import ReadWaveform
from videoscriptio.bootstrap.settings import Settings
from videoscriptio.infrastructure.exporters.archive import ZipExporter
from videoscriptio.infrastructure.exporters.images import PngExporter
from videoscriptio.infrastructure.exporters.markdown import MarkdownExporter
from videoscriptio.infrastructure.exporters.pdf import PdfExporter
from videoscriptio.infrastructure.exporters.text import SrtExporter, TxtExporter
from videoscriptio.infrastructure.filesystem.output_folder import DestinationFolder
from videoscriptio.infrastructure.filesystem.preferences import (
    JsonPreferences,
    RememberedFolder,
    RememberedIgnoredFolder,
    RememberedTheme,
    RememberedWindow,
)
from videoscriptio.infrastructure.filesystem.workspace import WorkspaceRoot
from videoscriptio.infrastructure.image_processing.detector import FFmpegChangeDetector
from videoscriptio.infrastructure.image_processing.processor import OpenCvImageProcessor
from videoscriptio.infrastructure.logging.events import LoggingJournal
from videoscriptio.infrastructure.media.binaries import locate_binaries
from videoscriptio.infrastructure.media.ffmpeg_audio import FFmpegAudioExtractor
from videoscriptio.infrastructure.media.ffmpeg_frames import FFmpegFrameReader
from videoscriptio.infrastructure.media.ffmpeg_waveform import FFmpegWaveformReader
from videoscriptio.infrastructure.media.ffprobe import FFprobeMediaProbe
from videoscriptio.infrastructure.media.process import ProcessRunner
from videoscriptio.infrastructure.security.source_validator import LocalSourceValidator
from videoscriptio.infrastructure.transcription.download import HttpsDownloader
from videoscriptio.infrastructure.transcription.models import MODELS, LocalSpeechModels
from videoscriptio.infrastructure.transcription.whisper import WhisperTranscriber
from videoscriptio.presentation.themes.palette import apply_theme, system_is_dark
from videoscriptio.presentation.themes.theme import Theme
from videoscriptio.presentation.viewmodels.background import BackgroundTasks
from videoscriptio.presentation.viewmodels.configure import ConfigureViewModel
from videoscriptio.presentation.viewmodels.export import ExportViewModel
from videoscriptio.presentation.viewmodels.messages import ignored_binaries
from videoscriptio.presentation.viewmodels.processing import ProcessingViewModel
from videoscriptio.presentation.viewmodels.review import ReviewViewModel
from videoscriptio.presentation.viewmodels.session import SessionViewModel
from videoscriptio.presentation.viewmodels.speech_model import SpeechModelViewModel
from videoscriptio.presentation.viewmodels.theme import ThemeViewModel
from videoscriptio.presentation.views.main_window import MainWindow


@dataclass(frozen=True, slots=True)
class UseCases:
    open_video: OpenVideo
    process_video: ProcessVideo
    workspaces: WorkspaceProvider
    speech_model: ManageSpeechModel
    add_capture: AddCapture
    read_waveform: ReadWaveform
    export_document: ExportDocumentUseCase
    ignored_binaries: Path | None = None


def _preferences(settings: Settings) -> JsonPreferences:
    return JsonPreferences(settings.data_dir / "preferencias.json")


def ignored_binaries_notice(use_cases: UseCases, settings: Settings) -> str:
    """El aviso de que no se usó la carpeta de FFmpeg indicada, una sola vez por carpeta."""
    if use_cases.ignored_binaries is None:
        return ""
    folder = str(use_cases.ignored_binaries)
    memory = RememberedIgnoredFolder(_preferences(settings))
    if memory.recall() == folder:
        return ""
    memory.remember(folder)
    return ignored_binaries(folder)


def build_use_cases(settings: Settings) -> UseCases:
    binaries = locate_binaries(
        settings.configured_binaries, settings.bundled_binaries, settings.search_path
    )
    runner = ProcessRunner()
    limits = settings.media_limits
    reader = FFmpegFrameReader(binaries, runner, limits)
    images = OpenCvImageProcessor(settings.change_thresholds)
    store = StoreCapture(reader, images)
    detector = FFmpegChangeDetector(binaries, runner, limits, settings.change_thresholds)
    models = LocalSpeechModels(
        settings.data_dir / "modelos",
        MODELS,
        _preferences(settings),
        HttpsDownloader(),
    )
    transcriber = WhisperTranscriber(
        settings.voice_worker,
        ProcessRunner(settings.voice_memory),
        settings.voice_threads,
        settings.voice_timeout_s,
    )
    transcribe = TranscribeVideo(
        FFmpegAudioExtractor(binaries, runner, limits), transcriber, models
    )
    captures = ExtractCaptures(store, detector, images, settings.capture_limits)
    return UseCases(
        open_video=OpenVideo(LocalSourceValidator(), FFprobeMediaProbe(binaries, runner, limits)),
        process_video=ProcessVideo(captures, transcribe, LoggingJournal()),
        workspaces=WorkspaceRoot(settings.data_dir / "trabajos"),
        speech_model=ManageSpeechModel(models, LoggingJournal()),
        add_capture=AddCapture(store),
        read_waveform=ReadWaveform(FFmpegWaveformReader(binaries, runner, limits)),
        export_document=ExportDocumentUseCase(
            {
                ExportFormat.TXT: TxtExporter(),
                ExportFormat.SRT: SrtExporter(),
                ExportFormat.MARKDOWN: MarkdownExporter(),
                ExportFormat.PNG: PngExporter(),
                ExportFormat.PDF: PdfExporter(),
                ExportFormat.ZIP: ZipExporter(),
            },
            DestinationFolder(),
            LoggingJournal(),
        ),
        ignored_binaries=binaries.ignored,
    )


def build_window(use_cases: UseCases, settings: Settings) -> MainWindow:
    tasks = BackgroundTasks(report=LoggingJournal().failure)
    session = SessionViewModel(tasks, use_cases.open_video)
    processing = ProcessingViewModel(tasks, session, use_cases.process_video, use_cases.workspaces)
    configure = ConfigureViewModel(
        session,
        SpeechModelViewModel(tasks, use_cases.speech_model),
        settings.output_dir,
        RememberedFolder(_preferences(settings)),
        settings.synced_folders,
    )
    review = ReviewViewModel(
        tasks, session, processing, use_cases.add_capture, use_cases.read_waveform
    )
    export = ExportViewModel(
        tasks, session, processing, review, configure, use_cases.export_document
    )
    memory = RememberedWindow(_preferences(settings))
    return MainWindow(
        tasks, session, configure, processing, review, export, _themes(settings), memory
    )


def _themes(settings: Settings) -> ThemeViewModel:
    """El tema recordado, aplicado a la aplicación antes de mostrar la ventana."""
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        raise RuntimeError("La aplicación de Qt debe existir antes de crear la ventana.")

    def apply(theme: Theme, follows_system: bool) -> None:
        apply_theme(app, theme, follows_system=follows_system)

    themes = ThemeViewModel(RememberedTheme(_preferences(settings)), apply, system_is_dark)
    app.styleHints().colorSchemeChanged.connect(themes.system_changed)
    themes.restore()
    return themes
