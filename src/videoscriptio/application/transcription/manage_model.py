from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from videoscriptio.application.ports.jobs import Cancellation, JobJournal
from videoscriptio.application.ports.transcription import InstalledModel, ModelOffer, SpeechModels
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError


@dataclass(frozen=True, slots=True)
class FolderCheck:
    """Resultado de probar una carpeta: el modelo si sirve, o lo que le falta."""

    model: InstalledModel | None
    missing: tuple[str, ...] = ()


class ManageSpeechModel:
    """Estado de los modelos de voz y las formas de obtenerlos o elegirlos."""

    def __init__(self, models: SpeechModels, journal: JobJournal) -> None:
        self._models = models
        self._journal = journal

    def installed(self) -> InstalledModel | None:
        return self._models.installed()

    def offers(self) -> tuple[ModelOffer, ...]:
        return self._models.offers()

    def choose(self, key: str) -> InstalledModel:
        return self._models.choose(key)

    def use_folder(self, folder: str) -> InstalledModel:
        return self._models.use_folder(folder)

    def check_folder(self, folder: str) -> FolderCheck:
        """Usa la carpeta si sirve. Si no, dice qué le falta en vez de solo rechazarla."""
        missing = self._models.missing_files(folder)
        if missing:
            return FolderCheck(None, missing)
        return FolderCheck(self._models.use_folder(folder))

    def speed(self, key: str) -> float | None:
        return self._models.speed(key)

    def install(
        self,
        key: str,
        *,
        consented: bool,
        on_progress: Callable[[float], None],
        cancellation: Cancellation,
    ) -> None:
        if not consented:
            raise PermissionError("la descarga necesita consentimiento")
        try:
            self._models.install(key, on_progress, cancellation)
        except VideoScriptioError as error:
            if error.code is not ErrorCode.CANCELLED:
                self._journal.record(
                    "download_failed", code=error.code.value, http=error.http_status
                )
            raise
