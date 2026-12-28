"""T08: qué se ofrece y qué se avisa antes de escribir. Sin Qt ni archivos."""

from dataclasses import replace

import pytest

from videoscriptio.application.exports.document import ExportFormat as F
from videoscriptio.application.exports.preview import NoticeKind, summarize
from videoscriptio.domain.captures import Capture, CaptureOrigin
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.segments import Segment

SEGMENTS = (Segment("s1", 1_000, 5_000, "Hola"), Segment("s2", 8_000, 12_000, "Adiós"))
CAPTURES = tuple(
    Capture(f"c{t}", t, f"c{t}.png", CaptureOrigin.MANUAL) for t in (2_000, 6_000, 9_500)
)
TEXT_FORMATS = {F.TXT, F.SRT, F.MARKDOWN}


def test_with_text_and_images_everything_is_offered():
    summary = summarize("Clase", SEGMENTS, CAPTURES)
    assert (summary.segments, summary.captures) == (2, 3)
    assert summary.available == set(F)


def test_text_only_does_not_offer_png():
    summary = summarize("Clase", SEGMENTS, ())
    assert F.PNG not in summary.available
    assert summary.available >= TEXT_FORMATS


def test_images_only_does_not_offer_text_formats():
    summary = summarize("Clase", (), CAPTURES)
    assert not TEXT_FORMATS & summary.available
    assert {F.PDF, F.PNG, F.ZIP} <= summary.available


def test_excluded_captures_do_not_count_and_do_not_open_png():
    excluded = tuple(replace(capture, included=False) for capture in CAPTURES)
    summary = summarize("Clase", SEGMENTS, excluded)
    assert summary.captures == 0
    assert F.PNG not in summary.available


def test_text_corrected_to_empty_does_not_count_as_text():
    emptied = tuple(replace(segment, edited_text="") for segment in SEGMENTS)
    summary = summarize("Clase", emptied, CAPTURES)
    assert summary.segments == 0
    assert not TEXT_FORMATS & summary.available


def test_with_nothing_included_there_is_nothing_to_export():
    excluded = tuple(replace(capture, included=False) for capture in CAPTURES)
    with pytest.raises(VideoScriptioError) as error:
        summarize("Clase", (), excluded)
    assert error.value.code is ErrorCode.EXPORT_EMPTY


def test_the_items_follow_the_screen_order_and_skip_what_is_not_selected():
    summary = summarize("Clase", SEGMENTS, CAPTURES)
    items = summary.items(frozenset({F.ZIP, F.PNG, F.TXT, F.PDF}))
    assert [(item.path, item.count) for item in items] == [
        ("Clase.pdf", 1),
        ("Clase.txt", 1),
        ("imagenes/", 3),
        ("Clase.zip", 1),
    ]


def test_items_never_list_a_format_that_would_come_out_empty():
    summary = summarize("Clase", (), CAPTURES)
    assert [item.format for item in summary.items(frozenset(F))] == [F.PDF, F.PNG, F.ZIP]


def test_markdown_without_png_warns_when_there_are_images():
    summary = summarize("Clase", SEGMENTS, CAPTURES)
    assert summary.notices(frozenset({F.MARKDOWN})) == (NoticeKind.MARKDOWN_WITHOUT_IMAGES,)
    assert summary.notices(frozenset({F.MARKDOWN, F.PDF})) == (NoticeKind.MARKDOWN_WITHOUT_IMAGES,)


def test_markdown_with_png_or_without_images_does_not_warn():
    summary = summarize("Clase", SEGMENTS, CAPTURES)
    assert summary.notices(frozenset({F.MARKDOWN, F.PNG})) == ()
    assert summary.notices(frozenset({F.PNG, F.PDF})) == ()
    text_only = summarize("Clase", SEGMENTS, ())
    assert text_only.notices(frozenset({F.MARKDOWN})) == ()
