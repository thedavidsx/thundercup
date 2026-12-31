from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath

from PySide6.QtCore import QObject, Qt, Signal

from videoscriptio.application.ports.transcription import InstalledModel, ModelOffer
from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.application.transcription.manage_model import FolderCheck, ManageSpeechModel
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.presentation.viewmodels.background import BackgroundTasks
from videoscriptio.presentation.viewmodels.messages import message

# Qué es cada modelo, en palabras simples. La lógica solo conoce su clave.
TITLES = {"precise": "Precisa", "small": "Liviana"}
DIFFERENCE = {
    "precise": "Entiende mejor los nombres, los números y las frases largas. "
    "Ocupa más espacio y tarda más.",
    "small": "Más pequeña y rápida, pero se equivoca más con nombres, términos técnicos "
    "y audio con ruido.",
}
MODEL_FILE = "model.bin"


@dataclass(frozen=True, slots=True)
class ModelRow:
    key: str
    title: str
    detail: str
    status: str
    action: str  # "download", "use" o "" si ya está en uso
    action_text: str
    in_use: bool


class SpeechModelViewModel(QObject):
    changed = Signal()
    _advanced = Signal(int)

    def __init__(self, tasks: BackgroundTasks, models: ManageSpeechModel) -> None:
        super().__init__()
        self._tasks = tasks
        self._models = models
        self._cancellation = CancellationSource()
        self._advanced.connect(self._show_progress, Qt.ConnectionType.QueuedConnection)
        self.downloading = ""  # clave del modelo que se está bajando
        self.retry_key = ""  # clave del modelo cuya descarga falló y se puede retomar
        self.percent = 0
        self.error = ""
        self.notice = ""
        self._installed = models.installed()
        self._offers = models.offers()

    # --- lo que muestra la vista

    @property
    def available(self) -> bool:
        return self._installed is not None

    @property
    def text(self) -> str:
        """Qué modelo está en uso, o qué hace falta."""
        if self.downloading:
            return f"Descargando el modelo {self._title(self.downloading)}   ·   {self.percent} %"
        if self._installed:
            return f"Modelo en uso: {self._label(self._installed)}"
        return (
            "Para transcribir hace falta un modelo de voz. Elige uno, se descarga una sola vez "
            "y después funciona sin conexión."
        )

    @property
    def rows(self) -> tuple[ModelRow, ...]:
        return tuple(self._row(offer) for offer in self._offers)

    @property
    def folder_hint(self) -> str:
        return (
            f"¿Ya tienes un modelo de faster-whisper? Elige su archivo {MODEL_FILE}: "
            "la carpeta que lo contiene es la que se usa."
        )

    def consent_detail(self, key: str) -> str:
        offer = self._offer(key)
        return (
            f"Modelo: {offer.name} ({TITLES.get(key, offer.name)})\nTamaño: "
            f"{format_size(offer.size_bytes)}\nLicencia: {offer.license}\n"
            f"Origen: {offer.origin}\nSe guardará en: {offer.location}\n\n"
            "Solo se descarga el modelo. Tus videos no salen de este equipo."
        )

    # --- acciones

    def install(self, key: str) -> None:
        """La vista llama aquí después de que la persona aceptó."""
        if self.downloading:
            return
        cancellation = self._cancellation = CancellationSource()
        self.downloading, self.percent = key, 0
        self._clear_messages()
        self.changed.emit()

        def progress(fraction: float) -> None:
            percent = int(fraction * 100)
            if percent != self.percent:
                self._advanced.emit(percent)

        def work() -> VideoScriptioError | None:
            try:
                self._models.install(
                    key, consented=True, on_progress=progress, cancellation=cancellation
                )
            except VideoScriptioError as error:
                return error  # entera: el mensaje puede necesitar el número del servidor
            return None

        def done(error: VideoScriptioError | None) -> None:
            if error is None:
                self._done(None)
            else:
                self._download_failed(key, error.code, error.http_status)

        self._tasks.submit(work, done, lambda code: self._download_failed(key, code))

    def retry(self) -> None:
        """Retoma la descarga que falló. La persona ya la había aceptado."""
        if self.retry_key:
            self.install(self.retry_key)

    def cancel(self) -> None:
        self._cancellation.request()

    def choose(self, key: str) -> None:
        self._clear_messages()
        self._tasks.submit(lambda: self._models.choose(key), self._done, self._failed)

    def use_file(self, path: str) -> None:
        """La persona eligió un archivo: sirve model.bin y se usa la carpeta que lo contiene."""
        if not path:
            return
        self._clear_messages()
        if PurePath(path).name.lower() != MODEL_FILE:
            self.error = f"Elige el archivo {MODEL_FILE} del modelo."
            self.changed.emit()
            return
        folder = str(PurePath(path).parent)
        self._tasks.submit(lambda: self._models.check_folder(folder), self._checked, self._failed)

    # --- internos

    def _clear_messages(self) -> None:
        """Lo que quedó de la acción anterior, incluida la oferta de reintentarla."""
        self.error = self.notice = self.retry_key = ""

    def _offer(self, key: str) -> ModelOffer:
        return next(offer for offer in self._offers if offer.key == key)

    def _title(self, key: str) -> str:
        return TITLES.get(key, key).lower()

    def _label(self, model: InstalledModel) -> str:
        if model.key:
            return f"{TITLES.get(model.key, model.name)} ({model.name})"
        return f"«{model.name}», un modelo de tu equipo"

    def _row(self, offer: ModelOffer) -> ModelRow:
        in_use = self._installed is not None and self._installed.key == offer.key
        title = TITLES.get(offer.key, offer.name)
        if offer.recommended:
            title += " (recomendada)"
        detail = f"{offer.name} · {format_size(offer.size_bytes)}. {DIFFERENCE.get(offer.key, '')}"
        speed = self._models.speed(offer.key)
        if speed is not None:
            detail += f" En este equipo tardó unos {_seconds(speed)} por cada minuto de audio."
        if in_use:
            status, action, action_text = "En uso", "", ""
        elif offer.installed:
            status, action, action_text = "Instalado en este equipo", "use", "Usar este"
        else:
            status = "No instalado"
            action, action_text = "download", f"Descargar ({format_size(offer.size_bytes)})"
        return ModelRow(offer.key, title, detail, status, action, action_text, in_use)

    def _show_progress(self, percent: int) -> None:
        self.percent = percent
        self.changed.emit()

    def _refresh(self) -> None:
        self.downloading = ""
        self._installed = self._models.installed()
        self._offers = self._models.offers()

    def _done(self, _result: object) -> None:
        self._refresh()
        if self._installed:
            self.notice = f"Ahora se usa: {self._label(self._installed)}."
        self.changed.emit()

    def _checked(self, check: FolderCheck) -> None:
        self._refresh()
        if check.model is not None:
            self.notice = f"Ahora se usa: {self._label(check.model)}."
        else:
            self.error = f"Esa carpeta no sirve como modelo. Le falta: {', '.join(check.missing)}."
            if self._installed:
                self.error += " Sigues usando el modelo anterior."
        self.changed.emit()

    def _download_failed(self, key: str, code: ErrorCode, http_status: int | None = None) -> None:
        self.retry_key = "" if code is ErrorCode.CANCELLED else key
        self._failed(code, http_status)

    def _failed(self, code: ErrorCode, http_status: int | None = None) -> None:
        self._refresh()
        cancelled = code is ErrorCode.CANCELLED
        self.error = (
            "Descarga cancelada. Puedes seguir solo con capturas."
            if cancelled
            else message(code, http_status)
        )
        self.changed.emit()


def format_size(size: int) -> str:
    if size >= 1_000_000_000:
        return f"{size / 1_000_000_000:.1f} GB".replace(".", ",")
    return f"{size / 1_000_000:.0f} MB"


def _seconds(value: float) -> str:
    return "menos de 1 s" if value < 1 else f"{value:.0f} s"
