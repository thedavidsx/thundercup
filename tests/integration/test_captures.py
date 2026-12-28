"""T05 sobre videos comprimidos reales, con tiempos conocidos."""

from pathlib import Path

import pytest

from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.bootstrap.composition import build_use_cases
from videoscriptio.domain.options import CaptureMethod, ExtractionOptions
from videoscriptio.infrastructure.filesystem.workspace import WorkspaceRoot

pytestmark = pytest.mark.media


class Sink(list):
    report = list.append


@pytest.fixture
def extract(settings, tmp_path):
    use_cases = build_use_cases(settings)

    def run(video, **options):
        media = use_cases.open_video.execute(str(video))
        workspace = WorkspaceRoot(tmp_path).create()
        result = use_cases.process_video.execute(
            media, ExtractionOptions(transcribe=False, **options), workspace, Sink(),
            CancellationSource(),
        )  # fmt: skip
        assert not result.incidents
        for capture in result.captures:
            assert Path(workspace.path(capture.file)).is_file()
            assert Path(workspace.path(capture.thumbnail)).stat().st_size < 200_000
        return [capture.time_ms for capture in result.captures]

    return run


@pytest.fixture(scope="module")
def screen_video(make_video):
    """1280 × 720, 24 s: pantalla fija, puntero en movimiento y aviso de 300 × 70 en [8, 10)."""
    return make_video(
        "pantalla.mp4",
        "-f", "lavfi", "-i", "color=0xE8ECEE:size=1280x720:rate=30:duration=24",
        "-f", "lavfi", "-i", "color=black:size=22x30:rate=30:duration=24",
        "-f", "lavfi", "-i", "color=0x203040:size=300x70:rate=30:duration=24",
        "-filter_complex",
        "[0]drawgrid=w=160:h=90:t=2:c=0x809098[a];"
        "[a][1]overlay=x='mod(90*t,1200)':y='300+200*sin(t)'[b];"
        "[b][2]overlay=x=950:y=620:enable='between(t,8,9.99)'",
        "-c:v", "libx264", "-crf", "30", "-pix_fmt", "yuv420p",
    )  # fmt: skip


@pytest.fixture(scope="module")
def clock_video(make_video):
    """30 s, tres escenas desde 0, 10 y 20 s y un marcador que avanza cada segundo."""
    return make_video(
        "reloj.mp4",
        "-f", "lavfi", "-i", "color=0x305080:size=1280x720:rate=30:duration=30",
        "-f", "lavfi", "-i", "color=white:size=26x26:rate=30:duration=30",
        "-filter_complex",
        "[0]drawbox=c=0xC08040:t=fill:enable='gte(t,10)',"
        "drawbox=x=200:y=120:w=800:h=400:c=0xE0F0E0:t=fill:enable='gte(t,20)'[a];"
        "[a][1]overlay=x='20+40*floor(t)':y=20",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
    )  # fmt: skip


def test_known_scenes(extract, clock_video):
    instants = extract(clock_video, method=CaptureMethod.VISUAL)
    assert len(instants) == 3
    for found, expected in zip(instants, (0, 10_000, 20_000), strict=True):
        assert 0 <= found - expected <= 500


def test_a_small_notice_without_captures_for_the_cursor(extract, screen_video):
    instants = extract(screen_video, method=CaptureMethod.VISUAL)
    assert len(instants) == 2
    assert 8000 <= instants[1] < 10_000


def test_hybrid_on_a_still_screen_drops_the_repeated_cadence(extract, screen_video):
    instants = extract(screen_video, method=CaptureMethod.HYBRID, interval_ms=5000)
    # 0 · aviso (8 s) · pantalla sin aviso (10 s); 5, 15 y 20 s repiten lo anterior.
    assert len(instants) == 3
    assert 8000 <= instants[1] < 10_000


def test_pure_interval_keeps_every_instant(extract, screen_video):
    instants = extract(
        screen_video, method=CaptureMethod.INTERVAL, interval_ms=5000, skip_similar=False
    )
    assert instants == [0, 5000, 10_000, 15_000, 20_000]


def test_manual_produces_nothing(extract, scenes_video):
    assert extract(scenes_video, method=CaptureMethod.MANUAL) == []


def test_times_do_not_drift_after_an_hour(extract, make_video):
    video = make_video(
        "largo.mkv", "-f", "lavfi",
        "-i", "color=gray:size=64x48:rate=30000/1001:duration=3700", "-c:v", "libx264",
        "-preset", "ultrafast", "-g", "300",
    )  # fmt: skip
    instants = extract(
        video, method=CaptureMethod.INTERVAL, interval_ms=1_800_000, skip_similar=False
    )
    frame = 1001 / 30
    assert len(instants) == 3
    for found, asked in zip(instants, (0, 1_800_000, 3_600_000), strict=True):
        assert 0 <= asked - found <= frame + 1
