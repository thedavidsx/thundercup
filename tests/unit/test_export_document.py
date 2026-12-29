"""Modelo del documento: orden, pausas, segmentos vacíos y nombres seguros."""

import pytest

from videoscriptio.application.exports.document import build_document
from videoscriptio.application.exports.names import safe_name
from videoscriptio.domain.captures import Capture, CaptureOrigin
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.segments import Segment


def capture(time_ms: int, included: bool = True) -> Capture:
    return Capture(
        f"c{time_ms:09d}", time_ms, f"c{time_ms:09d}.png", CaptureOrigin.MANUAL, included
    )


SEGMENTS = (
    Segment("s1", 1_000, 5_000, "Hola"),
    Segment("s2", 8_000, 12_000, "Mundo", edited_text="Mundo corregido"),
)


def test_captures_go_under_their_segment_and_pauses_stay_alone_in_order():
    document = build_document("Clase", SEGMENTS, [capture(9_000), capture(0), capture(6_000)], True)
    shape = [(e.start_ms, e.text, [c.time_ms for c in e.captures]) for e in document.entries]
    assert shape == [
        (0, None, [0]),
        (1_000, "Hola", []),
        (6_000, None, [6_000]),
        (8_000, "Mundo corregido", [9_000]),
    ]
    assert [c.name for c in document.captures] == [
        "001_00-00.png",
        "002_00-06.png",
        "003_00-09.png",
    ]


def test_an_edited_to_empty_segment_is_omitted_and_its_capture_stays_alone():
    emptied = (Segment("s1", 0, 5_000, "Hola", edited_text=""), SEGMENTS[1])
    document = build_document("Clase", emptied, [capture(2_000)], True)
    assert [e.text for e in document.entries] == [None, "Mundo corregido"]
    assert document.segments[0].start_ms == 8_000


def test_discarded_captures_do_not_enter():
    document = build_document("Clase", SEGMENTS, [capture(2_000, included=False)], True)
    assert document.captures == ()


def test_nothing_to_export_is_an_error():
    with pytest.raises(VideoScriptioError) as error:
        build_document("Clase", (), [capture(1_000, included=False)], True)
    assert error.value.code is ErrorCode.EXPORT_EMPTY


def test_long_videos_use_hours_in_names_and_clock():
    document = build_document(
        "Larga", (Segment("s1", 0, 4_000_000, "x"),), [capture(3_700_000)], True
    )
    assert document.captures[0].name == "001_01-01-40.png"
    assert document.clock(61_000) == "00:01:01"


def test_the_video_duration_decides_the_clock_even_if_what_is_exported_is_short():
    short = (Segment("s1", 0, 4_000, "x"),)
    assert build_document("Clase", short, [], True, duration_ms=3_599_999).clock(1_000) == "00:01"
    long = build_document("Clase", short, [capture(2_000)], True, duration_ms=3_600_000)
    assert long.clock(1_000) == "00:00:01"
    assert long.captures[0].name == "001_00-00-02.png"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Reunión de diseño ñandú", "Reunión de diseño ñandú"),
        ("CON", "CON_"),
        ("nul.txt", "nul_.txt"),
        ("com1", "com1_"),
        ("LPT9.v2", "LPT9_.v2"),
        ("informe.", "informe"),
        ("informe  ", "informe"),
        ("a/b\\c:d*e?f", "a_b_c_d_e_f"),
        ("..", "exportacion"),
        ("", "exportacion"),
        ("???", "exportacion"),
        ("x" * 200, "x" * 80),
    ],
)
def test_safe_names_for_windows(raw, expected):
    assert safe_name(raw) == expected
