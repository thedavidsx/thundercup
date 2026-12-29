"""Cancelar la transcripción sigue siendo inmediato aunque el proceso de voz esté reintentando."""

import sys
import time
import wave
from pathlib import Path

import numpy as np
import pytest

from videoscriptio.application.ports.transcription import InstalledModel, TranscriptionRequest
from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.infrastructure.media.process import ProcessRunner
from videoscriptio.infrastructure.transcription.whisper import WhisperTranscriber

SCRIPT = Path(__file__).parents[1] / "support" / "slow_voice.py"
MINUTES = 12
LIMIT_S = 5.0


def test_cancelling_while_the_voice_process_retries_dry_stretches_is_immediate(tmp_path):
    audio = tmp_path / "audio.wav"
    with wave.open(str(audio), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16_000)
        wav.writeframes(np.zeros(MINUTES * 60 * 16_000, dtype=np.int16).tobytes())
    source = CancellationSource()
    asked: list[float] = []

    def on_word(_word):
        # La primera palabra sale cuando termina el primer reintento: el proceso sigue trabajando.
        if not asked:
            asked.append(time.monotonic())
            source.request()

    transcriber = WhisperTranscriber([sys.executable, "-I", str(SCRIPT)], ProcessRunner(), 2, 600)
    began = time.monotonic()
    with pytest.raises(VideoScriptioError) as caught:
        transcriber.transcribe(
            str(audio),
            InstalledModel("m", str(tmp_path), "precise"),
            TranscriptionRequest("es", ""),
            source,
            on_word,
        )
    assert caught.value.code is ErrorCode.CANCELLED
    assert asked, "el proceso no llegó a entregar palabras"
    # Las palabras de un tramo seco se retienen mientras se reintenta: solo el primer minuto de
    # habla (16 segmentos de 0,2 s) ya toma más de 3 s antes de que salga la primera.
    assert asked[0] - began > 3.0
    assert time.monotonic() - asked[0] < LIMIT_S
    assert not (tmp_path / "voz.json").exists()
