"""Prueba decisiva de T01, segunda mitad: los mismos casos de uso con FFmpeg real."""

import hashlib
import struct
from pathlib import Path

import pytest

from tests.support.frame_code import frame_number
from videoscriptio.bootstrap.composition import build_use_cases
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError

pytestmark = pytest.mark.media


@pytest.fixture(scope="module")
def use_cases(settings):
    return build_use_cases(settings)


@pytest.fixture
def folder(use_cases):
    workspace = use_cases.workspaces.create()
    yield workspace
    workspace.discard()


def capture(use_cases, folder, media, at_ms):
    """La captura manual y los bytes del PNG que quedó en el área de trabajo."""
    stored = use_cases.add_capture.execute(media, at_ms, folder)
    return stored, Path(folder.path(stored.file)).read_bytes()


def png_size(png: bytes) -> tuple[int, int]:
    return struct.unpack(">II", png[16:24])


def test_reads_metadata(use_cases, scenes_video):
    media = use_cases.open_video.execute(str(scenes_video))
    assert media.name == "tres escenas ñandú.mp4"
    assert abs(media.duration_ms - 30_000) <= 70
    assert (media.width, media.height, media.has_audio) == (320, 240, True)


@pytest.mark.parametrize("at_ms", [0, 33, 34, 5000, 10_000, 9_999, 20_000, 29_999])
def test_captures_the_visible_frame_with_its_real_time(use_cases, scenes_video, folder, at_ms):
    media = use_cases.open_video.execute(str(scenes_video))
    stored, png = capture(use_cases, folder, media, at_ms)
    number = frame_number(png)
    # La marca informada corresponde al cuadro que muestra la imagen.
    assert stored.time_ms == number * 1000 // 30
    # Y es el visible en ese instante, no el siguiente.
    assert 0 <= at_ms - stored.time_ms <= 33


def test_the_original_is_untouched_and_the_same_frame_is_the_same_capture(
    use_cases, scenes_video, folder
):
    before = hashlib.sha256(scenes_video.read_bytes()).hexdigest()
    media = use_cases.open_video.execute(str(scenes_video))
    first, content = capture(use_cases, folder, media, 0)
    again, repeated = capture(use_cases, folder, media, 10)
    other, _ = capture(use_cases, folder, media, 15_000)
    assert again.id == first.id
    assert repeated == content
    assert other.id != first.id
    assert hashlib.sha256(scenes_video.read_bytes()).hexdigest() == before


def test_variable_frame_rate_offset_origin_and_rotation(use_cases, make_video, folder):
    vfr = make_video(
        "vfr.mkv", "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=10:duration=8",
        # Cuadros en 0, 1, 4 y 6,5 s; todo desplazado 5 s en el contenedor.
        "-vf", "select='eq(n,0)+eq(n,10)+eq(n,40)+eq(n,65)+eq(n,79)'",
        "-fps_mode", "vfr", "-output_ts_offset", "5", "-c:v", "libx264",
    )  # fmt: skip
    media = use_cases.open_video.execute(str(vfr))
    assert media.origin_ms == 5000
    times = [capture(use_cases, folder, media, at)[0].time_ms for at in (0, 3999, 4000, 6600)]
    assert times == [0, 1000, 4000, 6500]
    upright = make_video(
        "base.mp4", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30:duration=1",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
    )  # fmt: skip
    rotated = make_video("movil.mov", "-display_rotation", "90", "-i", str(upright), "-c", "copy")
    media = use_cases.open_video.execute(str(rotated))
    _, png = capture(use_cases, folder, media, 500)
    assert (media.width, media.height) == png_size(png) == (180, 320)


def test_damaged_video_is_reported(use_cases, scenes_video, tmp_path):
    broken = tmp_path / "roto.mp4"
    broken.write_bytes(scenes_video.read_bytes()[:3000])
    with pytest.raises(VideoScriptioError) as caught:
        use_cases.open_video.execute(str(broken))
    assert caught.value.code is ErrorCode.MEDIA_UNREADABLE
