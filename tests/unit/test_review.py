import pytest

from videoscriptio.application.synchronization.review import Review
from videoscriptio.domain.association import segment_at
from videoscriptio.domain.captures import Capture, CaptureOrigin
from videoscriptio.domain.job import JobResult
from videoscriptio.domain.segments import Segment

SEGMENTS = (
    Segment("a", 0, 3000, "El Árbol"),
    Segment("b", 3000, 5000, "segundo"),
    Segment("c", 7000, 9000, "tercero"),
)


def capture(time_ms, origin=CaptureOrigin.INTERVAL):
    return Capture(f"c{time_ms}", time_ms, f"c{time_ms}.png", origin)


@pytest.fixture
def review():
    return Review(JobResult((capture(6500), capture(3000), capture(4000)), SEGMENTS))


@pytest.mark.parametrize(
    ("instant", "expected"),
    [(0, "a"), (2999, "a"), (3000, "b"), (5000, None), (6500, None), (7000, "c"), (9000, None)],
)
def test_association_follows_half_open_intervals(instant, expected):
    found = segment_at(SEGMENTS, instant)
    assert (found.id if found else None) == expected


def test_with_overlap_the_latest_start_wins():
    overlapping = (Segment("a", 0, 10_000, "largo"), Segment("b", 2000, 4000, "corto"))
    assert segment_at(overlapping, 3000).id == "b"
    assert segment_at(overlapping, 5000).id == "a"


def test_captures_in_a_pause_are_kept_without_voice(review):
    assert [(c.time_ms, c.segment_id) for c in review.captures] == [
        (3000, "b"), (4000, "b"), (6500, None),
    ]  # fmt: skip


def test_selection_is_independent_from_position(review):
    assert review.capture_at(6499).id == "c4000"
    assert review.capture_at(100) is None
    review.include("c4000", False)
    assert review.capture_at(6499).id == "c4000"
    assert review.included_count == 2
    review.include_all(True)
    assert review.included_count == 3


def test_adding_the_same_frame_recovers_it(review):
    review.include("c4000", False)
    review.add(capture(4000, CaptureOrigin.MANUAL))
    assert len(review.captures) == 3
    assert review.included_count == 3
    review.add(capture(8000, CaptureOrigin.MANUAL))
    review.add(capture(100, CaptureOrigin.MANUAL))
    assert [c.time_ms for c in review.captures] == [100, 3000, 4000, 6500, 8000]
    assert review.captures[-1].segment_id == "c"


def test_corrections_keep_the_original_and_the_times(review):
    assert review.edit("b", "  corregido\n aquí ")
    segment = review.segments[1]
    assert (segment.text, segment.original_text) == ("corregido aquí", "segundo")
    assert (segment.start_ms, segment.end_ms) == (3000, 5000)
    assert not review.edit("b", "corregido aquí")
    assert review.edit("b", "segundo")
    assert review.segments[1].edited_text is None


def test_search_ignores_case_and_accents_and_sees_corrections(review):
    assert [s.id for s in review.search("ARBOL")] == ["a"]
    review.edit("c", "canción")
    assert [s.id for s in review.search("cancion")] == ["c"]
    assert review.search("tercero") == ()
    assert len(review.search("  ")) == 3
