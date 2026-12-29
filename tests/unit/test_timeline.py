import pytest

from videoscriptio.domain.media import Media
from videoscriptio.domain.timeline import Interval, format_clock


def test_interval_is_half_open():
    interval = Interval(3000, 5000)
    assert interval.contains(3000)
    assert interval.contains(4999)
    assert not interval.contains(5000)


@pytest.mark.parametrize(("start", "end"), [(-1, 10), (10, 10), (20, 10)])
def test_interval_rejects_impossible_ranges(start, end):
    with pytest.raises(ValueError, match="inválido"):
        Interval(start, end)


@pytest.mark.parametrize(
    ("ms", "expected"),
    [(0, "00:00"), (62_999, "01:02"), (3_599_999, "59:59"), (3_600_000, "01:00:00")],
)
def test_clock_grows_at_one_hour(ms, expected):
    assert format_clock(ms) == expected


def test_media_hides_its_path_and_clamps_the_end():
    media = Media("a", "v.mp4", "/privado/v.mp4", 30_000, 10, 10, 0, False)
    assert "privado" not in repr(media)
    assert media.clamp(30_000) == 29_999
    assert media.clamp(-5) == 0
