from __future__ import annotations

import contextlib
import json
from collections.abc import Callable, Sequence
from pathlib import Path

from videoscriptio.application.ports.jobs import Cancellation
from videoscriptio.application.ports.transcription import InstalledModel, TranscriptionRequest
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.phrases import RawWord
from videoscriptio.infrastructure.media.process import ProcessRunner

_MAX_LINE = 1024 * 1024
_SETTINGS = "voz.json"
_WORKER_ERRORS = {
    "model_invalid": ErrorCode.MODEL_INVALID,
    "transcription_failed": ErrorCode.TRANSCRIPTION_FAILED,
}


class WhisperTranscriber:
    """Lanza el proceso de voz y traduce sus líneas.

    `style` y la continuidad son los ajustes que se compararon al medir (D20): ejemplo de estilo
    para la puntuación y texto anterior como contexto con protección contra repeticiones. La
    medición dejó la continuidad solo para los modelos de `continuity_models` (la precisa) y el
    ejemplo de estilo en `hotwords` apagado: empeoró el error por palabra en las dos mediciones.
    En su lugar, los modelos de `opening_models` reciben el ejemplo como `initial_prompt`, solo al
    arrancar y al retomar sin contexto, para que la continuidad no arrastre un comienzo sin comas.
    """

    def __init__(
        self,
        worker: Sequence[str],
        runner: ProcessRunner,
        threads: int,
        timeout_s: float,
        *,
        style: bool = False,
        continuity_models: frozenset[str] = frozenset({"precise"}),
        opening_models: frozenset[str] = frozenset({"precise"}),
    ) -> None:
        self._worker = tuple(worker)
        self._runner = runner
        self._threads = threads
        self._timeout_s = timeout_s
        self._style = style
        self._continuity_models = continuity_models
        self._opening_models = opening_models

    def transcribe(
        self,
        audio: str,
        model: InstalledModel,
        request: TranscriptionRequest,
        cancellation: Cancellation,
        on_word: Callable[[RawWord], None],
    ) -> str | None:
        used: str | None = None
        finished = False
        pending = b""

        def consume(chunk: bytes) -> None:
            nonlocal pending, used, finished
            *lines, pending = (pending + chunk).split(b"\n")
            if len(pending) > _MAX_LINE:
                raise VideoScriptioError(ErrorCode.TRANSCRIPTION_FAILED)
            for line in lines:
                message = json.loads(line)
                if message["kind"] == "word":
                    used = str(message["language"]) or used
                    on_word(RawWord(int(message["start"]), int(message["end"]), message["text"]))
                elif message["kind"] == "error":
                    raise VideoScriptioError(
                        _WORKER_ERRORS.get(message["code"], ErrorCode.TRANSCRIPTION_FAILED)
                    )
                elif message["kind"] == "done":
                    finished = True

        settings = Path(audio).with_name(_SETTINGS)
        command = [*self._worker, audio, model.folder, str(settings)]
        try:
            settings.write_text(
                json.dumps(
                    {
                        "language": request.language,
                        "threads": self._threads,
                        "hotwords": request.hotwords,
                        "style": self._style,
                        "continuity": model.key in self._continuity_models,
                        "opening": model.key in self._opening_models,
                    }
                ),
                "utf8",
            )
            self._runner.stream(
                command, consume, timeout_s=self._timeout_s, cancellation=cancellation, live=True
            )
        except OSError as error:
            raise VideoScriptioError(ErrorCode.TRANSCRIPTION_FAILED) from error
        except (ValueError, KeyError, TypeError) as error:
            raise VideoScriptioError(ErrorCode.TRANSCRIPTION_FAILED) from error
        except VideoScriptioError as error:
            if error.code is ErrorCode.ENGINE_FAILED:
                raise VideoScriptioError(ErrorCode.TRANSCRIPTION_FAILED) from error
            raise
        finally:
            with contextlib.suppress(OSError):
                settings.unlink()
        if not finished:
            raise VideoScriptioError(ErrorCode.TRANSCRIPTION_FAILED)
        return used
