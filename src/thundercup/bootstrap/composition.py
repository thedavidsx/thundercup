"""Raíz de composición: el único módulo que une casos de uso con adaptadores concretos."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtWidgets import QApplication

from thundercup.application.captures.add_capture import AddCapture
from thundercup.application.captures.extract_captures import ExtractCaptures
from thundercup.application.captures.store_capture import StoreCapture
from thundercup.application.exports.document import ExportFormat
from thundercup.application.exports.export_document import ExportDocumentUseCase
from thundercup.application.ports.workspace import WorkspaceProvider
from thundercup.application.synchronization.process_video import ProcessVideo
from thundercup.application.transcription.manage_model import ManageSpeechModel
from thundercup.application.transcription.transcribe_video import TranscribeVideo
from thundercup.application.video.open_video import OpenVideo
from thundercup.application.video.read_waveform import ReadWaveform
from thundercup.bootstrap.settings import Settings
from thundercup.infrastructure.exporters.archive import ZipExporter
from thundercup.infrastructure.exporters.images import PngExporter
from thundercup.infrastructure.exporters.markdown import MarkdownExporter
from thundercup.infrastructure.exporters.pdf import PdfExporter
from thundercup.infrastructure.exporters.text import SrtExporter, TxtExporter
from thundercup.infrastructure.filesystem.output_folder import DestinationFolder
from thundercup.infrastructure.filesystem.preferences import (
    JsonPreferences,
    RememberedFolder,
    RememberedTheme,
    RememberedWindow,
)
from thundercup.infrastructure.filesystem.workspace import WorkspaceRoot
from thundercup.infrastructure.image_processing.detector import FFmpegChangeDetector
from thundercup.infrastructure.image_processing.processor import OpenCvImageProcessor
from thundercup.infrastructure.logging.events import LoggingJournal
from thundercup.infrastructure.media.binaries import locate_binaries
from thundercup.infrastructure.media.ffmpeg_audio import FFmpegAudioExtractor
from thundercup.infrastructure.media.ffmpeg_frames import FFmpegFrameReader
from thundercup.infrastructure.media.ffmpeg_waveform import FFmpegWaveformReader
from thundercup.infrastructure.media.ffprobe import FFprobeMediaProbe
from thundercup.infrastructure.media.process import ProcessRunner
from thundercup.infrastructure.security.source_validator import LocalSourceValidator
from thundercup.infrastructure.transcription.download import HttpsDownloader
from thundercup.infrastructure.transcription.models import MODELS, LocalSpeechModels
from thundercup.infrastructure.transcription.whisper import WhisperTranscriber
from thundercup.presentation.themes.palette import apply_theme, system_is_dark
from thundercup.presentation.themes.theme import Theme
from thundercup.presentation.viewmodels.background import BackgroundTasks
from thundercup.presentation.viewmodels.configure import ConfigureViewModel
from thundercup.presentation.viewmodels.export import ExportViewModel
from thundercup.presentation.viewmodels.processing import ProcessingViewModel
from thundercup.presentation.viewmodels.review import ReviewViewModel
from thundercup.presentation.viewmodels.session import SessionViewModel
from thundercup.presentation.viewmodels.speech_model import SpeechModelViewModel
from thundercup.presentation.viewmodels.theme import ThemeViewModel
from thundercup.presentation.views.main_window import MainWindow


@dataclass(frozen=True, slots=True)
class UseCases:
    open_video: OpenVideo
    process_video: ProcessVideo
    workspaces: WorkspaceProvider
    speech_model: ManageSpeechModel
    add_capture: AddCapture
    read_waveform: ReadWaveform
    export_document: ExportDocumentUseCase


def _preferences(settings: Settings) -> JsonPreferences:
    return JsonPreferences(settings.data_dir / "preferencias.json")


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
        speech_model=ManageSpeechModel(models),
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
    )


def build_window(use_cases: UseCases, settings: Settings) -> MainWindow:
    tasks = BackgroundTasks()
    session = SessionViewModel(tasks, use_cases.open_video)
    processing = ProcessingViewModel(tasks, session, use_cases.process_video, use_cases.workspaces)
    configure = ConfigureViewModel(
        session,
        SpeechModelViewModel(tasks, use_cases.speech_model),
        settings.output_dir,
        RememberedFolder(_preferences(settings)),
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
