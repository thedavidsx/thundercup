from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from videoscriptio.application.ports.jobs import Cancellation
from videoscriptio.domain.media import Media
from videoscriptio.domain.phrases import RawWord


@dataclass(frozen=True, slots=True)
class ModelOffer:
    """Un modelo que se puede descargar, con lo que se muestra antes de pedir consentimiento.

    `key` lo identifica ante la vista; `installed` dice si ya está en el equipo.
    """

    key: str
    name: str
    origin: str
    size_bytes: int
    location: str = field(repr=False)
    license: str = ""
    installed: bool = False
    recommended: bool = False


@dataclass(frozen=True, slots=True)
class InstalledModel:
    """El modelo en uso. `key` vacío es una carpeta que eligió la persona."""

    name: str
    folder: str = field(repr=False)
    key: str = ""


@dataclass(frozen=True, slots=True)
class TranscriptionRequest:
    """Lo que se le pide al motor. `hotwords` es texto de la persona: no se registra."""

    language: str | None
    hotwords: str = field(default="", repr=False)


class AudioExtractor(Protocol):
    def extract(self, media: Media, destination: str, cancellation: Cancellation) -> None:
        """Escribe WAV mono de 16 kHz cuyo inicio es el instante 0 de reproducción."""
        ...


class Transcriber(Protocol):
    def transcribe(
        self,
        audio: str,
        model: InstalledModel,
        request: TranscriptionRequest,
        cancellation: Cancellation,
        on_word: Callable[[RawWord], None],
    ) -> str | None:
        """Entrega palabras con su tiempo a medida que salen. Devuelve el idioma usado, si hubo
        voz. Juntarlas en frases es asunto de la aplicación, no del motor."""
        ...


class SpeechModels(Protocol):
    def installed(self) -> InstalledModel | None:
        """El modelo en uso, si hay alguno."""
        ...

    def offers(self) -> tuple[ModelOffer, ...]:
        """Los modelos que se ofrecen, el recomendado primero."""
        ...

    def choose(self, key: str) -> InstalledModel:
        """Pasa a usar uno ya instalado. Lanza MODEL_MISSING si no lo está."""
        ...

    def use_folder(self, folder: str) -> InstalledModel:
        """Adopta un modelo que ya está en el equipo. Lanza MODEL_INVALID si no sirve."""
        ...

    def missing_files(self, folder: str) -> tuple[str, ...]:
        """Qué le falta a esa carpeta para servir de modelo. Vacío si sirve."""
        ...

    def install(
        self, key: str, on_progress: Callable[[float], None], cancellation: Cancellation
    ) -> None:
        """Descarga el modelo y lo deja en uso. Llamar solo con el consentimiento de la persona."""
        ...

    def speed(self, key: str) -> float | None:
        """Segundos que tarda por minuto de audio en este equipo, si alguna vez se midió."""
        ...

    def record_speed(self, key: str, seconds_per_minute: float) -> None: ...
