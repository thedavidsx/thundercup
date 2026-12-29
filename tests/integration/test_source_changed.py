"""El video que se lee es el que se importó. Con FFmpeg real.

El original es rojo y el que lo reemplaza, azul: nada del segundo puede salir como resultado del
primero. Los dos traen la voz sintética, así que si el audio se entregara habría texto.
"""

import logging
import shutil
from collections.abc import Callable, Sequence
from pathlib import Path

import cv2
import numpy as np
import pytest

from tests.support.synthetic_model import PHRASE, build
from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.bootstrap.composition import build_use_cases
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.job import Incident, Task
from videoscriptio.domain.options import CaptureMethod, ExtractionOptions
from videoscriptio.infrastructure.filesystem.workspace import WorkspaceRoot
from videoscriptio.infrastructure.media.process import ProcessRunner

pytestmark = pytest.mark.media
VOICE = Path(__file__).parents[1] / "resources" / "voz.ogg"

# 10 s: cinco capturas, en 0, 2, 4, 6 y 8 s.
BOTH = ExtractionOptions(method=CaptureMethod.INTERVAL, interval_ms=2000, skip_similar=False)
CAPTURES = ExtractionOptions(
    transcribe=False, method=CaptureMethod.INTERVAL, interval_ms=2000, skip_similar=False
)
VISUAL = ExtractionOptions(transcribe=False, method=CaptureMethod.VISUAL)
TEXT = ExtractionOptions(captures=False)

# Con qué argumento se reconoce cada lectura del video.
FRAME, INDEX, DETECTION = "image2pipe", "packet=pts_time,flags", "rawvideo"
AUDIO, WAVEFORM = "pcm_s16le", "s16le"


def _clip(make_video, name: str, color: str, rate: int) -> Path:
    return make_video(
        name,
        "-f", "lavfi", "-i", f"color={color}:size=320x240:rate={rate}:duration=10",
        "-i", str(VOICE),
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac",
        "-t", "10",
    )  # fmt: skip


@pytest.fixture(scope="module")
def original(make_video) -> Path:
    return _clip(make_video, "original rojo.mp4", "red", 10)


@pytest.fixture(scope="module")
def other(make_video) -> Path:
    """Otra cadencia a propósito: un índice de marcas suyo no sirve para el original."""
    return _clip(make_video, "otro azul.mp4", "blue", 2)


@pytest.fixture(scope="module")
def model(tmp_path_factory):
    return build(tmp_path_factory.mktemp("modelo") / "mini")


@pytest.fixture
def use_cases(settings, model):
    use_cases = build_use_cases(settings)
    use_cases.speech_model.use_folder(str(model))
    return use_cases


@pytest.fixture
def video(original, tmp_path) -> Path:
    return Path(shutil.copy2(original, tmp_path / "reunión privada.mp4"))


@pytest.fixture
def workspace(tmp_path):
    workspace = WorkspaceRoot(tmp_path / "trabajos").create()
    yield workspace
    workspace.discard()


@pytest.fixture(params=["reemplazado", "eliminado"])
def change(request, video, other):
    """Lo que le pasa al archivo después de importarlo y el código que corresponde."""
    if request.param == "eliminado":
        return video.unlink, ErrorCode.SOURCE_NOT_FOUND
    return lambda: shutil.copyfile(other, video), ErrorCode.SOURCE_CHANGED


@pytest.fixture
def at_engine(monkeypatch):
    """Ejecuta algo justo antes o justo después del FFmpeg número `nth` que hace esa lectura.

    «Antes» es un cambio que el motor alcanza a leer; «después», uno que ocurre con la lectura
    ya hecha. En los dos casos el resultado no se puede entregar.
    """
    original_stream = ProcessRunner.stream

    def arm(reading: str, action: Callable[[], object], *, nth: int = 1, when="before") -> None:
        seen = 0

        def stream(self, command: Sequence[str], consume, **options) -> str:
            nonlocal seen
            if reading in command:
                seen += 1
            mine = reading in command and seen == nth
            if mine and when == "before":
                action()
            errors = original_stream(self, command, consume, **options)
            if mine and when == "after":
                action()
            return errors

        monkeypatch.setattr(ProcessRunner, "stream", stream)

    return arm


class Sink(list):
    report = list.append


def process(use_cases, media, workspace, options, cancellation=None, previous=None, sink=None):
    return use_cases.process_video.execute(
        media,
        options,
        workspace,
        Sink() if sink is None else sink,
        cancellation or CancellationSource(),
        previous,
    )


def is_red(png: str) -> bool:
    blue, _green, red = cv2.imdecode(np.fromfile(png, np.uint8), cv2.IMREAD_COLOR).mean((0, 1))
    return red > 200 and blue < 50


def files(workspace) -> list[str]:
    return sorted(
        path.name
        for path in Path(workspace.path("x.png")).parent.iterdir()
        if path.suffix in (".png", ".jpg", ".wav", ".json")
    )


def code_of(action: Callable[[], object]) -> ErrorCode:
    with pytest.raises(VideoScriptioError) as caught:
        action()
    return caught.value.code


def test_changed_before_processing(use_cases, video, workspace, change):
    apply, code = change
    media = use_cases.open_video.execute(str(video))
    apply()
    result = process(use_cases, media, workspace, BOTH)
    assert result.incidents == (Incident(Task.CAPTURES, code), Incident(Task.TRANSCRIPTION, code))
    assert (result.captures, result.segments) == ((), ())
    assert files(workspace) == []


@pytest.mark.parametrize("when", ["before", "after"])
def test_changed_during_the_captures(use_cases, video, workspace, change, at_engine, when):
    apply, code = change
    media = use_cases.open_video.execute(str(video))
    at_engine(FRAME, apply, nth=3, when=when)
    result = process(use_cases, media, workspace, CAPTURES)
    assert result.incidents == (Incident(Task.CAPTURES, code),)
    # Lo obtenido antes se conserva, y es todo del original.
    assert [capture.time_ms for capture in result.captures] == [0, 2000]
    assert all(is_red(workspace.path(capture.file)) for capture in result.captures)
    assert len(files(workspace)) == 4  # dos imágenes y sus miniaturas


@pytest.mark.parametrize("when", ["before", "after"])
def test_changed_while_looking_for_changes(use_cases, video, workspace, change, at_engine, when):
    apply, code = change
    media = use_cases.open_video.execute(str(video))
    at_engine(DETECTION, apply, when=when)
    result = process(use_cases, media, workspace, VISUAL)
    assert result.incidents == (Incident(Task.CAPTURES, code),)
    assert result.captures == ()
    assert files(workspace) == []


@pytest.mark.parametrize("when", ["before", "after"])
def test_changed_during_the_audio(use_cases, video, workspace, change, at_engine, when):
    apply, code = change
    media = use_cases.open_video.execute(str(video))
    at_engine(AUDIO, apply, when=when)
    result = process(use_cases, media, workspace, TEXT)
    assert result.incidents == (Incident(Task.TRANSCRIPTION, code),)
    assert result.segments == ()
    assert files(workspace) == []


def test_changed_before_a_manual_capture(use_cases, video, workspace, change):
    apply, code = change
    media = use_cases.open_video.execute(str(video))
    first = use_cases.add_capture.execute(media, 0, workspace)
    apply()
    assert code_of(lambda: use_cases.add_capture.execute(media, 5000, workspace)) is code
    assert files(workspace) == sorted([first.file, first.thumbnail])


@pytest.mark.parametrize("when", ["before", "after"])
def test_changed_during_a_manual_capture(use_cases, video, workspace, change, at_engine, when):
    apply, code = change
    media = use_cases.open_video.execute(str(video))
    at_engine(FRAME, apply, when=when)
    assert code_of(lambda: use_cases.add_capture.execute(media, 5000, workspace)) is code
    assert files(workspace) == []


def test_an_index_read_from_another_file_is_not_kept(
    use_cases, video, other, workspace, at_engine, tmp_path
):
    media = use_cases.open_video.execute(str(video))
    saved = Path(shutil.copy2(video, tmp_path / "respaldo.mp4"))
    at_engine(INDEX, lambda: shutil.copyfile(other, video))
    assert code_of(lambda: use_cases.add_capture.execute(media, 1300, workspace)) is (
        ErrorCode.SOURCE_CHANGED
    )
    # El original vuelve, con su tamaño y su fecha: el índice tiene que ser el suyo.
    shutil.copy2(saved, video)
    assert use_cases.add_capture.execute(media, 1300, workspace).time_ms == 1300


@pytest.mark.parametrize("when", ["before", "after"])
def test_changed_during_the_waveform(use_cases, video, change, at_engine, when):
    apply, code = change
    media = use_cases.open_video.execute(str(video))
    at_engine(WAVEFORM, apply, when=when)
    assert code_of(lambda: use_cases.read_waveform.execute(media, CancellationSource())) is code


def test_changed_before_the_waveform(use_cases, video, change):
    apply, code = change
    media = use_cases.open_video.execute(str(video))
    apply()
    assert code_of(lambda: use_cases.read_waveform.execute(media, CancellationSource())) is code


def test_changed_before_a_retry(use_cases, video, workspace, change):
    apply, code = change
    media = use_cases.open_video.execute(str(video))
    cancellation = CancellationSource()

    class CancelAtThird(Sink):
        def report(self, progress):
            if progress.fraction == 0.4:
                cancellation.request()

    first = process(use_cases, media, workspace, BOTH, cancellation, sink=CancelAtThird())
    assert first.cancelled
    assert len(first.captures) == 2
    assert first.segments == ()  # el texto queda para el reintento
    kept = files(workspace)

    apply()
    again = process(use_cases, media, workspace, BOTH, previous=first)
    assert again.incidents == (Incident(Task.CAPTURES, code), Incident(Task.TRANSCRIPTION, code))
    assert again.captures == first.captures
    assert again.segments == first.segments
    assert files(workspace) == kept


def test_cancelling_a_changed_video_is_still_a_cancellation(
    use_cases, video, other, workspace, at_engine
):
    media = use_cases.open_video.execute(str(video))
    cancellation = CancellationSource()

    def change_and_cancel():
        shutil.copyfile(other, video)
        cancellation.request()

    at_engine(AUDIO, change_and_cancel)
    result = process(use_cases, media, workspace, TEXT, cancellation)
    assert result.cancelled
    assert result.incidents == ()


def _accents(root: Path) -> Path:
    return root / "Reuniones de planificación" / "Año 2026 · Ñuñoa" / "sesión de diseño.mp4"


def _long(root: Path) -> Path:
    """Sobre los 260 caracteres de la ruta clásica de Windows."""
    folder = root
    while len(str(folder)) < 270:
        folder /= "carpeta con un nombre bien largo"
    return folder / "sesión.mp4"


@pytest.mark.parametrize("place", [_accents, _long])
def test_an_untouched_video_raises_nothing(use_cases, original, workspace, tmp_path, place):
    target = place(tmp_path)
    try:
        target.parent.mkdir(parents=True)
        shutil.copy2(original, target)
    except OSError as error:  # Windows sin las rutas largas habilitadas
        pytest.skip(f"este equipo no admite la ruta: {type(error).__name__}")
    media = use_cases.open_video.execute(str(target))
    result = process(use_cases, media, workspace, BOTH)
    assert result.incidents == ()
    assert len(result.captures) == 5
    assert [segment.text for segment in result.segments] == [PHRASE]
    assert process(use_cases, media, workspace, VISUAL).incidents == ()
    assert use_cases.add_capture.execute(media, 5000, workspace).time_ms == 5000
    assert use_cases.read_waveform.execute(media, CancellationSource())


def test_neither_the_log_nor_the_repr_says_which_file(use_cases, video, other, workspace, caplog):
    caplog.set_level(logging.INFO, "videoscriptio")
    media = use_cases.open_video.execute(str(video))
    shutil.copyfile(other, video)
    process(use_cases, media, workspace, BOTH)
    assert "code=source_changed" in caplog.text
    assert "reunión" not in caplog.text
    assert str(video.parent) not in caplog.text
    shown = repr(media)
    assert str(video.parent) not in shown
    assert str(media.size) not in shown
    assert str(media.modified_ns) not in shown
