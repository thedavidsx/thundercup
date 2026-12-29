from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from videoscriptio.application.ports.storage import FolderMemory
from videoscriptio.domain.options import CaptureMethod, ExtractionOptions
from videoscriptio.presentation.viewmodels.session import SessionViewModel
from videoscriptio.presentation.viewmodels.speech_model import SpeechModelViewModel

LANGUAGES: tuple[tuple[str, str | None], ...] = (
    ("Automático", None),
    ("Español", "es"),
    ("Inglés", "en"),
    ("Portugués", "pt"),
)
METHODS: tuple[tuple[str, CaptureMethod], ...] = (
    ("Híbrido", CaptureMethod.HYBRID),
    ("Cambio visual", CaptureMethod.VISUAL),
    ("Intervalo", CaptureMethod.INTERVAL),
    ("Manual", CaptureMethod.MANUAL),
)
METHOD_HELP = {
    CaptureMethod.HYBRID: "Combina una imagen por intervalo con los cambios de pantalla.",
    CaptureMethod.VISUAL: "Toma una imagen cuando cambia lo que se ve.",
    CaptureMethod.INTERVAL: "Toma una imagen cada cierto tiempo, desde el inicio.",
    CaptureMethod.MANUAL: "Eliges cada imagen al revisar el video.",
}
ONEDRIVE_WARNING = (
    "Esta carpeta está dentro de OneDrive: lo que guardes aquí puede sincronizarse "
    "fuera de este equipo."
)


class ConfigureViewModel(QObject):
    changed = Signal()

    def __init__(
        self,
        session: SessionViewModel,
        model: SpeechModelViewModel,
        default_output_dir: Path,
        memory: FolderMemory,
        synced_folders: tuple[Path, ...] = (),
    ) -> None:
        super().__init__()
        self._session = session
        self._memory = memory
        self._synced_folders = synced_folders
        self.model = model
        model.changed.connect(self.changed)
        self.options = ExtractionOptions()
        self.output_dir = Path(memory.recall() or default_output_dir)
        session.replaced.connect(self._reset)

    def update(self, **changes: object) -> None:
        method = changes.get("method")
        if isinstance(method, CaptureMethod) and "skip_similar" not in changes:
            # Por intervalo puro se respeta la cadencia, salvo que la persona active el filtro.
            changes["skip_similar"] = method is not CaptureMethod.INTERVAL
        self.options = replace(self.options, **changes)  # type: ignore[arg-type]
        self.changed.emit()

    def choose_output(self, folder: str) -> None:
        if folder:
            self.output_dir = Path(folder)
            self._memory.remember(folder)
            self.changed.emit()

    @property
    def output_warning(self) -> str:
        """Solo avisa: la carpeta la elige la persona. Compara rutas, sin mirar el disco."""
        inside = any(self.output_dir.is_relative_to(root) for root in self._synced_folders)
        return ONEDRIVE_WARNING if inside else ""

    @property
    def can_transcribe(self) -> bool:
        media = self._session.media
        return media is not None and media.has_audio

    @property
    def transcription_reason(self) -> str:
        if self._session.media and not self._session.media.has_audio:
            return "Este video no tiene audio."
        return ""

    @property
    def note(self) -> str:
        options = self.options
        if not options.any_task:
            return "Selecciona al menos una tarea."
        if options.transcribe and not self.model.available:
            return "Instala el modelo de voz o desmarca la transcripción para seguir."
        if options.transcribe and options.captures:
            return "El texto y las capturas se vinculan por su tiempo en el video."
        return "Solo se generará el texto." if options.transcribe else "Solo se extraerán imágenes."

    @property
    def can_start(self) -> bool:
        media = self._session.media
        ready = self.model.available or not self.options.transcribe
        return media is not None and ready and self.options.allowed_for(media)

    def _reset(self) -> None:
        self.options = replace(ExtractionOptions(), transcribe=self.can_transcribe)
        self.changed.emit()
