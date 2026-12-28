"""Proceso aparte que transcribe un WAV y escribe un JSON por línea.

Se ejecuta aislado para poder detenerlo en cualquier momento: la inferencia no se interrumpe
desde fuera de otro modo. No usa red: recibe la carpeta completa del modelo y le entrega al
motor muestras ya decodificadas, así que tampoco abre archivos multimedia.

    python -m videoscriptio.infrastructure.transcription.worker <wav> <modelo> <ajustes.json>

Los ajustes viajan en un archivo y no en la línea de comandos: las palabras propias son texto de
la persona y no deben quedar a la vista de la lista de procesos.
"""

from __future__ import annotations

import json
import os
import re
import sys
import wave
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from videoscriptio.domain.hallucination import ContinuityGuard, Heard, is_doubtful
from videoscriptio.domain.phrases import RawWord
from videoscriptio.domain.punctuation import DryRun, is_better
from videoscriptio.domain.segments import clean_text
from videoscriptio.domain.voice_prompt import clean_names, echoes_example, example_for, fit_prompt

RATE = 16_000
CHUNK_S = 20 * 60
SEARCH_S = 30
DETECT_SEGMENTS = 4  # una reunión puede empezar con silencio o música: se mira más de un tramo
PROMPT_TOKENS = 200  # el motor recorta a 223; queda margen
_REDO_MARGIN_S = 0.5
_LANGUAGE = re.compile(r"^[a-z]{2,3}$")


@dataclass(frozen=True, slots=True)
class Settings:
    language: str | None
    threads: int
    hotwords: str = ""
    style: bool = True  # el ejemplo de estilo va con las palabras propias, en todas las ventanas
    continuity: bool = False
    opening: bool = False  # el ejemplo va solo al arrancar y al retomar sin contexto


def load_settings(path: str) -> Settings:
    data = json.loads(Path(path).read_text("utf8"))
    language = data.get("language")
    if language is not None and not (isinstance(language, str) and _LANGUAGE.match(language)):
        raise ValueError("idioma inválido")
    return Settings(
        language=language,
        threads=max(1, min(64, int(data["threads"]))),
        hotwords=clean_names(str(data.get("hotwords", ""))),
        style=bool(data.get("style", True)),
        continuity=bool(data.get("continuity", False)),
        opening=bool(data.get("opening", False)),
    )


def quietest(samples: NDArray[np.int16], window: int) -> int:
    """Centro de la ventana con menos energía: ahí conviene cortar."""
    usable = len(samples) // window * window
    if usable == 0:
        return len(samples)
    blocks = samples[:usable].reshape(-1, window).astype(np.float32)
    return int(np.argmin((blocks**2).mean(axis=1))) * window + window // 2


def read_chunks(
    path: str, chunk_s: int = CHUNK_S, search_s: int = SEARCH_S
) -> Iterator[tuple[int, NDArray[np.float32]]]:
    """Entrega (ms de inicio, muestras) en tramos cortados en un silencio.

    Un video largo no se carga completo en memoria.
    """
    with wave.open(path, "rb") as source:
        if (source.getframerate(), source.getnchannels(), source.getsampwidth()) != (RATE, 1, 2):
            raise ValueError("se esperaba WAV mono de 16 kHz y 16 bits")
        position = 0
        pending = np.empty(0, dtype=np.int16)
        while True:
            wanted = chunk_s * RATE - len(pending)
            fresh = np.frombuffer(source.readframes(wanted), dtype=np.int16)
            samples = np.concatenate([pending, fresh])
            if len(samples) == 0:
                return
            if len(fresh) < wanted:
                yield position * 1000 // RATE, samples.astype(np.float32) / np.float32(32768)
                return
            tail = len(samples) - search_s * RATE
            cut = tail + quietest(samples[tail:], RATE // 2)
            yield position * 1000 // RATE, samples[:cut].astype(np.float32) / np.float32(32768)
            position += cut
            pending = samples[cut:]


def emit(kind: str, **values: str | int) -> None:
    # os.write evita depender de sys.stdout, que un ejecutable sin consola puede no tener.
    os.write(1, (json.dumps({"kind": kind, **values}) + "\n").encode("ascii"))


def heard_from(segment: Any, shift_ms: int) -> Heard:  # noqa: ANN401 - segmento del motor
    """Lo que dijo el motor, con los tiempos corridos `shift_ms`.

    Las palabras se aceptan solo si unidas dan el texto del segmento. Si no, el segmento entero
    pasa como una sola unidad: el texto nunca cambia por reagrupar.
    """
    start = shift_ms + round(segment.start * 1000)
    end = shift_ms + round(segment.end * 1000)
    words = tuple(
        RawWord(shift_ms + round(w.start * 1000), shift_ms + round(w.end * 1000), w.word)
        for w in (segment.words or ())
    )
    if clean_text("".join(w.text for w in words)) != clean_text(segment.text):
        words = (RawWord(start, max(end, start + 1), segment.text),)
    return Heard(start, end, segment.text, segment.no_speech_prob, segment.avg_logprob, words)


class Voice:
    """El motor con los ajustes ya aplicados."""

    def __init__(self, model: Any, settings: Settings) -> None:  # noqa: ANN401 - motor sin tipos
        self._model = model
        self._settings = settings
        self.language = settings.language
        self._prompt: str | None = None
        self._opening = ""
        self._example = ""
        self._continuity = False

    def _count(self, text: str) -> int:
        return len(self._model.hf_tokenizer.encode(" " + text, add_special_tokens=False).ids)

    def detect(self, samples: NDArray[np.float32]) -> str | None:
        """El idioma con varios tramos de voz, o None si en este tramo no hay voz."""
        if not self._model.model.is_multilingual:
            return "en"
        try:
            language, _probability, _all = self._model.detect_language(
                samples, vad_filter=True, language_detection_segments=DETECT_SEGMENTS
            )
        except ValueError:  # sin voz no hay nada que reunir
            return None
        return str(language)

    def choose_language(self, samples: NDArray[np.float32]) -> bool:
        """Fija el idioma si aún no está. Dice si ya se puede transcribir."""
        if self.language is None:
            self.language = self.detect(samples)
            if self.language is None:
                return False
        if self._prompt is None:
            settings = self._settings
            self._example = example_for(self.language) if settings.style or settings.opening else ""
            # Con `opening` el ejemplo nunca va en las palabras propias: esas llegan a todas las
            # ventanas y el ejemplo solo debe estar donde el motor no tiene texto anterior.
            self._opening = self._example if settings.opening else ""
            in_words = "" if settings.opening else self._example
            self._prompt = fit_prompt(in_words, settings.hotwords, self._count, PROMPT_TOKENS)
            # La continuidad copia el estilo de lo anterior: sin un ejemplo que imitar deja todo
            # sin signos (medido con habla real). Sin ejemplo, el idioma se transcribe como siempre.
            self._continuity = settings.continuity and bool(self._example)
        return True

    def _segments(self, samples: NDArray[np.float32], *, context: bool) -> Iterator[Any]:
        segments, _info = self._model.transcribe(
            samples,
            language=self.language,
            beam_size=5,
            vad_filter=True,
            word_timestamps=True,
            condition_on_previous_text=context,
            hotwords=self._prompt or None,
            initial_prompt=self._opening or None,
        )
        yield from segments

    def chunk(
        self, samples: NDArray[np.float32], offset_ms: int, out: Callable[[Heard], None]
    ) -> None:
        """Transcribe un tramo y entrega lo asentado, sin ecos del ejemplo ni silencios llenos.

        Con continuidad y ejemplo de arranque además vigila la puntuación: un tramo largo sin un
        solo signo final se vuelve a transcribir una vez, desde su comienzo y con el ejemplo, y se
        queda la versión que puntúa mejor. Luego se sigue con una llamada nueva, que también
        arranca con el ejemplo. Todo ocurre dentro del proceso de voz, que se puede matar en
        cualquier momento: cancelar no espera a ningún reintento.
        """
        if not self._continuity:
            for segment in self._segments(samples, context=False):
                heard = heard_from(segment, offset_ms)
                if self._worth_keeping(heard):
                    out(heard)
            return
        run = DryRun() if self._opening else None

        def release(heard: Heard) -> None:
            if run is None:
                out(heard)
                return
            for item in run.push(heard):
                out(item)

        def settle(heard: Heard) -> None:
            if self._worth_keeping(heard):
                release(heard)

        guard = ContinuityGuard()
        position = 0
        while position < len(samples):
            resumed = False
            for segment in self._segments(samples[position:], context=True):
                verdict = guard.push(heard_from(segment, offset_ms + position * 1000 // RATE))
                for heard in verdict.settled:
                    settle(heard)
                if verdict.redo is not None:
                    heards, resume_ms = self._listen(
                        samples, offset_ms, verdict.redo, context=False
                    )
                    for heard in heards:
                        release(heard)
                    position = self._resume(samples, offset_ms, resume_ms, position)
                    resumed = True
                    break
                if run is not None and run.dry:
                    for heard in guard.flush():
                        settle(heard)
                    if run.dry:
                        position = self._retry(samples, offset_ms, run, out, position)
                        resumed = True
                        break
            if not resumed:
                break
        for heard in guard.flush():
            settle(heard)
        if run is not None:
            if run.dry:
                self._retry(samples, offset_ms, run, out, len(samples))
            for heard in run.take():
                out(heard)

    def _worth_keeping(self, heard: Heard) -> bool:
        """Ni eco del ejemplo ni texto sobre un silencio o un bucle."""
        echo = bool(self._example) and echoes_example(heard.text, self._example)
        return not echo and not is_doubtful(heard)

    def _listen(
        self,
        samples: NDArray[np.float32],
        offset_ms: int,
        span: tuple[int, int],
        *,
        context: bool,
    ) -> tuple[list[Heard], int]:
        """Vuelve a transcribir un tramo y devuelve lo que oyó y dónde retomar.

        El margen de medio segundo a cada lado es solo contexto para el motor: cada palabra sale
        una vez. Se quedan las palabras cuyo centro cae desde el inicio del tramo y las que
        empiezan antes de su fin; la que queda partida en el fin entra entera y se retoma donde
        ella termina, así ninguna se repite ni se pierde donde se reanuda.
        """
        margin = int(_REDO_MARGIN_S * RATE)
        start = max(0, (span[0] - offset_ms) * RATE // 1000 - margin)
        end = min(len(samples), (span[1] - offset_ms) * RATE // 1000 + margin)
        shift = offset_ms + start * 1000 // RATE
        resume_ms = span[1]
        found: list[Heard] = []
        for segment in self._segments(samples[start:end], context=context):
            heard = heard_from(segment, shift)
            words = tuple(
                w
                for w in heard.words
                if (w.start_ms + w.end_ms) / 2 >= span[0] and w.start_ms < span[1]
            )
            if not words:
                continue
            resume_ms = max(resume_ms, words[-1].end_ms)
            kept = replace(
                heard,
                start_ms=words[0].start_ms,
                end_ms=words[-1].end_ms,
                text="".join(w.text for w in words),
                words=words,
            )
            if self._worth_keeping(kept):
                found.append(kept)
        return found, resume_ms

    def _retry(
        self,
        samples: NDArray[np.float32],
        offset_ms: int,
        run: DryRun,
        out: Callable[[Heard], None],
        position: int,
    ) -> int:
        """Segunda versión, con contexto y con el ejemplo, de un tramo largo sin signos finales.

        Se reintenta una sola vez: sea cual sea el resultado, el tramo queda entregado y la
        transcripción sigue desde su final. Si el hablante de verdad no puntúa, el próximo tramo
        que se mire es el doble de largo (`DryRun.retried`).
        """
        held = run.take()
        span = (held[0].start_ms, held[-1].end_ms)
        again, resume_ms = self._listen(samples, offset_ms, span, context=True)
        better = is_better(held, again)
        run.retried(better)
        for heard in again if better else held:
            out(heard)
        return self._resume(samples, offset_ms, resume_ms if better else span[1], position)

    @staticmethod
    def _resume(samples: NDArray[np.float32], offset_ms: int, resume_ms: int, position: int) -> int:
        """La muestra donde retomar; siempre avanza, así un reproceso no puede dar vueltas."""
        resume = min(len(samples), max(0, (resume_ms - offset_ms) * RATE // 1000))
        return max(resume, position + RATE // 4)


def transcribe(audio: str, model_folder: str, settings: Settings) -> None:
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HOME"] = str(Path(audio).parent)
    import onnxruntime
    from faster_whisper import WhisperModel

    onnxruntime.disable_telemetry_events()
    try:
        model = WhisperModel(
            model_folder,
            device="cpu",
            compute_type="int8",
            cpu_threads=settings.threads,
            local_files_only=True,
        )
    except (RuntimeError, ValueError, OSError):
        emit("error", code="model_invalid")
        return
    voice = Voice(model, settings)

    def send(heard: Heard) -> None:
        for word in heard.words:
            emit(
                "word",
                start=word.start_ms,
                end=word.end_ms,
                text=word.text,
                language=voice.language or "",
            )

    for offset_ms, samples in read_chunks(audio):
        if voice.choose_language(samples):
            voice.chunk(samples, offset_ms, send)
    emit("done")


def main(arguments: list[str]) -> int:
    audio, model_folder, settings_path = arguments
    try:
        transcribe(audio, model_folder, load_settings(settings_path))
    except MemoryError:
        emit("error", code="transcription_failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
