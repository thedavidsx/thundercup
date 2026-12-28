"""T04 con faster-whisper y CTranslate2 reales y un modelo en miniatura (tests/support)."""

import logging
import wave
from pathlib import Path

import numpy as np
import pytest

from tests.support.synthetic_model import PHRASE, build
from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.application.transcription.transcribe_video import TranscribeVideo
from videoscriptio.bootstrap.composition import build_use_cases
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.options import ExtractionOptions
from videoscriptio.infrastructure.filesystem.workspace import WorkspaceRoot
from videoscriptio.infrastructure.media.ffmpeg_audio import FFmpegAudioExtractor
from videoscriptio.infrastructure.media.process import ProcessRunner

pytestmark = pytest.mark.media
VOICE = Path(__file__).parents[1] / "resources" / "voz.ogg"
OPTIONS = ExtractionOptions(captures=False)


class Sink(list):
    report = list.append


@pytest.fixture(scope="module")
def model(tmp_path_factory):
    return build(tmp_path_factory.mktemp("modelo") / "mini")


@pytest.fixture
def use_cases(settings, model):
    use_cases = build_use_cases(settings)
    use_cases.speech_model.use_folder(str(model))
    return use_cases


@pytest.fixture(scope="module")
def spoken_video(make_video):
    """El audio parte 3 s después que la imagen."""
    return make_video(
        "voz.mkv", "-f", "lavfi", "-i", "color=size=160x120:rate=10:duration=20",
        "-itsoffset", "3", "-i", str(VOICE), "-c:v", "libx264", "-c:a", "copy",
    )  # fmt: skip


def process(use_cases, video, tmp_path, cancellation=None):
    media = use_cases.open_video.execute(str(video))
    workspace = WorkspaceRoot(tmp_path).create()
    sink = Sink()
    result = use_cases.process_video.execute(
        media, OPTIONS, workspace, sink, cancellation or CancellationSource()
    )
    return result, sink, workspace


def test_the_real_engine_returns_whole_phrases_through_word_times(
    use_cases, spoken_video, tmp_path
):
    result, sink, workspace = process(use_cases, spoken_video, tmp_path)
    assert not result.incidents
    assert [segment.text for segment in result.segments] == [PHRASE]
    assert 0 <= result.segments[0].start_ms < result.segments[0].end_ms
    assert sink[-1].fraction is not None
    assert not Path(workspace.path("audio.wav")).exists()
    assert not Path(workspace.path("voz.json")).exists()


def test_the_audio_the_engine_receives_starts_with_the_playback(
    use_cases, binaries, limits, spoken_video, tmp_path
):
    """El modelo en miniatura no mide tiempos: el desfase se comprueba en el audio que recibe.

    La voz parte 3 s después que la imagen, así que el WAV debe traer silencio al comienzo.
    """
    media = use_cases.open_video.execute(str(spoken_video))
    wav = tmp_path / "audio.wav"
    FFmpegAudioExtractor(binaries, ProcessRunner(), limits).extract(
        media, str(wav), CancellationSource()
    )
    with wave.open(str(wav)) as source:
        samples = np.frombuffer(source.readframes(source.getnframes()), dtype=np.int16)
    loud = np.abs(samples.astype(np.int32)) > 500
    first = int(np.argmax(loud)) / source.getframerate()
    assert 2.5 <= first <= 4.0


def test_silence_invents_nothing(use_cases, make_video, tmp_path):
    silent = make_video(
        "silencio.mp4", "-f", "lavfi", "-i", "color=size=160x120:rate=10:duration=8",
        "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-shortest", "-c:v", "libx264",
    )  # fmt: skip
    result, _, _ = process(use_cases, silent, tmp_path)
    assert result.silent
    assert result.segments == ()


def test_music_without_voice_invents_nothing(use_cases, make_video, tmp_path):
    music = make_video(
        "musica.mp4", "-f", "lavfi", "-i", "color=size=160x120:rate=10:duration=8",
        "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=16000:duration=8",
        "-shortest", "-c:v", "libx264",
    )  # fmt: skip
    result, _, _ = process(use_cases, music, tmp_path)
    assert result.segments == ()


def test_cancelling_the_engine(use_cases, spoken_video, tmp_path):
    source = CancellationSource()
    sink = Sink()
    media = use_cases.open_video.execute(str(spoken_video))
    workspace = WorkspaceRoot(tmp_path).create()

    class CancelOnTranscribe(Sink):
        def report(self, progress):
            sink.append(progress)
            if progress.stage == "transcribing":
                source.request()

    result = use_cases.process_video.execute(
        media, OPTIONS, workspace, CancelOnTranscribe(), source
    )
    assert result.cancelled
    assert not Path(workspace.path("audio.wav")).exists()


def test_a_broken_model_is_reported(use_cases, model, spoken_video, tmp_path):
    broken = tmp_path / "roto"
    broken.mkdir()
    for file in model.iterdir():
        (broken / file.name).write_bytes(file.read_bytes()[:200_000])
    (broken / "tokenizer.json").write_bytes((model / "tokenizer.json").read_bytes())
    use_cases.speech_model.use_folder(str(broken))
    result, _, _ = process(use_cases, spoken_video, tmp_path / "t")
    assert result.incidents[0].code is ErrorCode.MODEL_INVALID


def test_neither_output_nor_logs_carry_the_dialogue(
    use_cases, spoken_video, tmp_path, capfd, caplog
):
    caplog.set_level(logging.DEBUG)
    process(use_cases, spoken_video, tmp_path)
    captured = capfd.readouterr()
    everything = captured.out + captured.err + caplog.text
    assert "prueba" not in everything
    assert spoken_video.name not in everything


def test_without_a_model_nothing_is_downloaded(settings, binaries, limits, spoken_video, tmp_path):
    class NoModels:
        def installed(self):
            return None

        def install(self, *_):
            raise AssertionError("no debe descargar")

    media = build_use_cases(settings).open_video.execute(str(spoken_video))
    transcribe = TranscribeVideo(
        FFmpegAudioExtractor(binaries, ProcessRunner(), limits), None, NoModels()
    )
    with pytest.raises(VideoScriptioError) as caught:
        transcribe.execute(
            media, OPTIONS, WorkspaceRoot(tmp_path).create(), Sink(), CancellationSource(), print
        )
    assert caught.value.code is ErrorCode.MODEL_MISSING
