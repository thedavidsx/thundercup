"""TranscribeVideo sin motor: frases completas, palabras propias y velocidad medida."""

import pytest

from videoscriptio.application.ports.transcription import InstalledModel
from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.application.transcription.transcribe_video import TranscribeVideo
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.media import Media
from videoscriptio.domain.options import ExtractionOptions
from videoscriptio.domain.phrases import RawWord

MEDIA = Media("a", "v.mp4", "/x/v.mp4", 120_000, 320, 240, 0, True)
MODEL = InstalledModel("Whisper small", "/m", "small")


class Workspace:
    def __init__(self):
        self.removed = []

    def ensure_space(self, size):
        pass

    def path(self, name):
        return f"/w/{name}"

    def remove(self, name):
        self.removed.append(name)


class Audio:
    def extract(self, media, destination, cancellation):
        pass


class Sink(list):
    report = list.append


class Models:
    def __init__(self, model=MODEL):
        self.model, self.speeds = model, {}

    def installed(self):
        return self.model

    def record_speed(self, key, seconds):
        self.speeds[key] = seconds


class Engine:
    def __init__(self, words, fail=None):
        self.words, self.fail, self.requests = words, fail, []

    def transcribe(self, audio, model, request, cancellation, on_word):
        self.requests.append(request)
        for word in self.words:
            on_word(word)
        if self.fail:
            raise VideoScriptioError(self.fail)
        return "es"


def words(text, start=0):
    return [
        RawWord(start + n * 400, start + n * 400 + 300, token if n == 0 else f" {token}")
        for n, token in enumerate(text.split())
    ]


def run(engine, models=None, options=None):
    collected, workspace = [], Workspace()
    transcribe = TranscribeVideo(Audio(), engine, models or Models())
    try:
        language = transcribe.execute(
            MEDIA, options or ExtractionOptions(captures=False), workspace, Sink(),
            CancellationSource(), collected.append,
        )  # fmt: skip
    except VideoScriptioError as error:
        return collected, workspace, error.code
    return collected, workspace, language


def test_the_engines_words_become_whole_phrases():
    engine = Engine(words("Hola, buenas tardes. Hoy vemos tres temas.", 1000))
    phrases, workspace, language = run(engine)
    assert [p.text.strip() for p in phrases] == ["Hola, buenas tardes.", "Hoy vemos tres temas."]
    assert phrases[0].start_ms == 1000 and language == "es"
    assert workspace.removed == ["audio.wav"]


def test_the_language_and_the_names_reach_the_engine_without_being_printed():
    engine = Engine([])
    run(engine, options=ExtractionOptions(language="es", hotwords="Marcela, ACME", captures=False))
    request = engine.requests[0]
    assert (request.language, request.hotwords) == ("es", "Marcela, ACME")
    assert "Marcela" not in repr(request)
    assert "ACME" not in repr(ExtractionOptions(hotwords="ACME"))


def test_if_the_engine_fails_what_was_gathered_is_kept():
    engine = Engine(words("Una frase completa. Otra a medias"), fail=ErrorCode.TRANSCRIPTION_FAILED)
    phrases, _, code = run(engine)
    assert code is ErrorCode.TRANSCRIPTION_FAILED
    assert [p.text.strip() for p in phrases] == ["Una frase completa.", "Otra a medias"]


def test_without_a_model_nothing_runs():
    engine = Engine(words("hola"))
    phrases, _, code = run(engine, Models(None))
    assert code is ErrorCode.MODEL_MISSING and phrases == [] and engine.requests == []


def test_the_speed_is_recorded_only_for_a_known_model_and_a_long_enough_video(monkeypatch):
    clock = iter([100.0, 160.0, 200.0, 260.0])  # 60 s para 2 minutos de audio, dos veces
    monkeypatch.setattr(
        "videoscriptio.application.transcription.transcribe_video.time.monotonic",
        lambda: next(clock),
    )
    models = Models()
    run(Engine([]), models)
    assert models.speeds == {"small": pytest.approx(30.0)}
    own = Models(InstalledModel("mío", "/m"))
    run(Engine([]), own)
    assert own.speeds == {}


def test_a_failed_or_short_run_does_not_pollute_the_measurement():
    models = Models()
    run(Engine([], fail=ErrorCode.TRANSCRIPTION_FAILED), models)
    assert models.speeds == {}
    short = Media("a", "v.mp4", "/x/v.mp4", 30_000, 320, 240, 0, True)
    TranscribeVideo(Audio(), Engine([]), models).execute(
        short, ExtractionOptions(captures=False), Workspace(), Sink(), CancellationSource(), print
    )
    assert models.speeds == {}
