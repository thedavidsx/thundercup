from __future__ import annotations

import time
from collections.abc import Callable

from videoscriptio.application.ports.jobs import Cancellation, Progress, ProgressSink, Stage
from videoscriptio.application.ports.transcription import (
    AudioExtractor,
    SpeechModels,
    Transcriber,
    TranscriptionRequest,
)
from videoscriptio.application.ports.workspace import Workspace
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.media import Media
from videoscriptio.domain.options import ExtractionOptions
from videoscriptio.domain.phrases import RawWord, group_phrases
from videoscriptio.domain.segments import RawSegment

AUDIO = "audio.wav"
_BYTES_PER_MS = 32  # 16 kHz, mono, 16 bits
_MIN_MEASURABLE_MS = 60_000  # con menos de un minuto de audio el tiempo no dice nada


class TranscribeVideo:
    def __init__(
        self, audio: AudioExtractor, transcriber: Transcriber, models: SpeechModels
    ) -> None:
        self._audio = audio
        self._transcriber = transcriber
        self._models = models

    def execute(
        self,
        media: Media,
        options: ExtractionOptions,
        workspace: Workspace,
        sink: ProgressSink,
        cancellation: Cancellation,
        collect: Callable[[RawSegment], None],
    ) -> str | None:
        """Entrega frases completas. Si se cancela o falla, entrega las que alcanzó a reunir."""
        model = self._models.installed()
        if model is None:
            raise VideoScriptioError(ErrorCode.MODEL_MISSING)
        workspace.ensure_space(media.duration_ms * _BYTES_PER_MS)
        sink.report(Progress(Stage.PREPARING_AUDIO))
        words: list[RawWord] = []
        try:
            self._audio.extract(media, workspace.path(AUDIO), cancellation)
            sink.report(Progress(Stage.TRANSCRIBING))

            def receive(word: RawWord) -> None:
                words.append(word)
                fraction = min(1.0, max(0.0, word.end_ms / media.duration_ms))
                sink.report(Progress(Stage.TRANSCRIBING, fraction))

            request = TranscriptionRequest(options.language, options.hotwords)
            started = time.monotonic()
            language = self._transcriber.transcribe(
                workspace.path(AUDIO), model, request, cancellation, receive
            )
            self._remember_speed(model.key, media.duration_ms, time.monotonic() - started)
            return language
        finally:
            workspace.remove(AUDIO)
            for phrase in group_phrases(words):
                collect(phrase)

    def _remember_speed(self, key: str, duration_ms: int, seconds: float) -> None:
        if key and duration_ms >= _MIN_MEASURABLE_MS:
            self._models.record_speed(key, seconds / (duration_ms / 60_000))
