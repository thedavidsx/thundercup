import random
from collections import Counter

import pytest

from videoscriptio.application.synchronization.review import Review, describe_lost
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


def reviewed(review):
    """Lo que hace una persona: corrige, desmarca y agrega una captura en una pausa."""
    review.edit("b", "corregido")
    review.include("c3000", False)
    review.add(capture(5500, CaptureOrigin.MANUAL))
    return review


def marks(review):
    return [(c.time_ms, c.included, c.origin) for c in review.captures]


def test_reloading_the_same_result_keeps_everything_the_person_did(review):
    original = JobResult((capture(3000), capture(4000), capture(6500)), SEGMENTS)
    before = (reviewed(review).segments, review.captures)
    review.reload(original)
    review.reload(original)
    assert (review.segments, review.captures) == before
    assert review.corrected


def test_repeated_captures_keep_their_mark_and_the_manual_ones_stay(review):
    reviewed(review).reload(
        JobResult((capture(2000), capture(3000), capture(8000)), SEGMENTS),
    )
    interval, manual = CaptureOrigin.INTERVAL, CaptureOrigin.MANUAL
    assert marks(review) == [
        (2000, True, interval),
        (3000, False, interval),  # volvió a salir: conserva la marca
        (5500, True, manual),  # no la trae el resultado: se queda igual
        (8000, True, interval),
    ]
    assert review.segments[1].text == "corregido"


def test_a_manual_capture_that_comes_out_again_is_not_duplicated(review):
    reviewed(review).include("c5500", False)
    review.reload(JobResult((capture(3000), capture(5500)), SEGMENTS))
    assert marks(review) == [
        (3000, False, CaptureOrigin.INTERVAL),
        (5500, False, CaptureOrigin.MANUAL),
    ]
    review.reload(JobResult((capture(3000),), SEGMENTS))  # y sigue siendo de la persona
    assert [c.time_ms for c in review.captures] == [3000, 5500]


def test_a_new_transcription_replaces_the_text_and_relinks_the_captures(review):
    again = (Segment("s1", 5000, 6000, "otro texto"),)
    reviewed(review).reload(JobResult((capture(3000),), again))
    assert review.segments == again
    assert not review.corrected
    assert [(c.time_ms, c.segment_id) for c in review.captures] == [(3000, None), (5500, "s1")]


def test_a_correction_back_to_the_original_is_not_a_correction(review):
    assert not review.corrected
    review.edit("b", "")
    assert review.corrected
    review.edit("b", "segundo")
    assert not review.corrected


def test_search_ignores_case_and_accents_and_sees_corrections(review):
    assert [s.id for s in review.search("ARBOL")] == ["a"]
    review.edit("c", "canción")
    assert [s.id for s in review.search("cancion")] == ["c"]
    assert review.search("tercero") == ()
    assert len(review.search("  ")) == 3


# TC-019: al transcribir de nuevo, una corrección pasa solo a su misma frase.


def times_and_text(segment):
    return segment.start_ms, segment.end_ms, segment.original_text


def renumbered(*heard):
    """Como los entrega otra transcripción: el identificador depende solo de la posición."""
    return tuple(
        Segment(f"s{n}", start, end, text) for n, (start, end, text) in enumerate(heard, 1)
    )


AGAIN = tuple(map(times_and_text, SEGMENTS))
A, B, C = AGAIN


def corrected_and_heard_again(*heard):
    review = Review(JobResult(segments=SEGMENTS))
    for segment_id, text in (("a", "uno"), ("b", "dos"), ("c", "tres")):
        review.edit(segment_id, text)
    review.reload(JobResult(segments=renumbered(*heard)))
    return review


def kept(review):
    return [
        (*times_and_text(s), s.edited_text) for s in review.segments if s.edited_text is not None
    ]


def lost(review):
    return [(s.start_ms, s.edited_text) for s in review.lost]


@pytest.mark.parametrize(
    ("heard", "expected_kept", "expected_lost"),
    [
        pytest.param(AGAIN, [(*A, "uno"), (*B, "dos"), (*C, "tres")], [], id="todo igual"),
        pytest.param(
            (*AGAIN, (9000, 9900, "cuarto")),
            [(*A, "uno"), (*B, "dos"), (*C, "tres")],
            [],
            id="segmentos nuevos al final",
        ),
        pytest.param((A, C), [(*A, "uno"), (*C, "tres")], [(3000, "dos")], id="uno eliminado"),
        pytest.param(
            (A, (3000, 4000, "seg"), (4000, 5000, "undo"), C),
            [(*A, "uno"), (*C, "tres")],
            [(3000, "dos")],
            id="uno dividido",
        ),
        pytest.param(
            (A, (3001, 5000, "segundo"), (7000, 9001, "tercero")),
            [(*A, "uno")],
            [(3000, "dos"), (7000, "tres")],
            id="mismo texto en otro tiempo",
        ),
        pytest.param(
            (A, (3000, 5000, "Segundo"), C),
            [(*A, "uno"), (*C, "tres")],
            [(3000, "dos")],
            id="mismo tiempo con otro texto",
        ),
        pytest.param((), [], [(0, "uno"), (3000, "dos"), (7000, "tres")], id="sin voz"),
    ],
)
def test_a_correction_moves_only_to_the_same_times_and_text(heard, expected_kept, expected_lost):
    review = corrected_and_heard_again(*heard)
    assert kept(review) == expected_kept
    assert lost(review) == expected_lost
    assert [times_and_text(s) for s in review.segments] == list(heard)


def test_a_new_phrase_before_shifts_the_identifiers_but_not_the_corrections():
    review = corrected_and_heard_again((1000, 2000, "nuevo"), B, C)
    assert [(s.original_text, s.edited_text) for s in review.segments] == [
        ("nuevo", None),
        ("segundo", "dos"),
        ("tercero", "tres"),
    ]
    assert lost(review) == [(0, "uno")]


def test_two_identical_phrases_keep_each_correction_in_its_turn():
    twice = ((0, 1000, "sí"), (0, 1000, "sí"))
    review = Review(JobResult(segments=renumbered(*twice)))
    review.edit("s2", "la segunda")
    review.reload(JobResult(segments=renumbered(*twice, (2000, 3000, "ya"))))
    assert [s.edited_text for s in review.segments] == [None, "la segunda", None]
    review.reload(JobResult(segments=renumbered(twice[0])))  # queda una sola: era la primera
    assert [s.edited_text for s in review.segments] == [None]
    assert lost(review) == [(0, "la segunda")]


def test_an_emptied_phrase_is_also_a_correction():
    review = Review(JobResult(segments=SEGMENTS))
    review.edit("b", "")
    review.reload(JobResult(segments=renumbered(*AGAIN)))
    assert [s.edited_text for s in review.segments] == [None, "", None]
    review.reload(JobResult(segments=renumbered(A, C)))
    assert lost(review) == [(3000, "")]


def test_lost_corrections_stay_until_they_are_dismissed():
    review = corrected_and_heard_again(A, C)
    review.reload(JobResult(segments=renumbered(C)))
    review.reload(JobResult(segments=renumbered(C)))  # el mismo resultado no las repite
    assert lost(review) == [(0, "uno"), (3000, "dos")]
    assert kept(review) == [(*C, "tres")]
    review.dismiss_lost()
    assert review.lost == ()
    assert kept(review) == [(*C, "tres")]


@pytest.mark.parametrize(
    ("duration_ms", "clock"), [(9000, "00:03"), (3_600_000, "00:00:03")], ids=["corto", "una hora"]
)
def test_the_lost_ones_are_listed_with_their_minute_and_their_correction(duration_ms, clock):
    review = Review(JobResult(segments=SEGMENTS))
    review.edit("b", "corregido")
    review.edit("c", "")
    review.reload(JobResult())
    empty = clock.replace("03", "07")
    assert describe_lost(review.lost, duration_ms) == (
        f"[{clock}] corregido\n\n[{empty}] (dejaste esta frase sin texto)"
    )
    assert describe_lost((), duration_ms) == ""


def random_transcription(rng):
    """Pocos tiempos y textos posibles, para que coincidan, se repitan y se solapen."""
    heard = sorted(
        (start, start + rng.choice((1000, 2000)), rng.choice(("sí", "no", "ya")))
        for start in rng.choices((0, 1000, 2000), k=rng.randrange(9))
    )
    return renumbered(*heard)


@pytest.mark.parametrize("seed", range(20))
def test_kept_plus_shown_are_always_the_corrections_there_were(seed):
    rng = random.Random(seed)
    for _ in range(100):
        review = Review(JobResult(segments=random_transcription(rng)))
        made = Counter()
        for number, segment in enumerate(review.segments):
            if rng.random() < 0.6:
                text = f"corrección {number}"  # única: delata si cambia de frase
                review.edit(segment.id, text)
                made[(*times_and_text(segment), text)] += 1
        for _again in range(rng.randrange(1, 4)):  # sin cerrar el cuadro entre una y otra
            heard = random_transcription(rng)
            review.reload(JobResult(segments=heard))
            assert [times_and_text(s) for s in review.segments] == list(map(times_and_text, heard))
        shown = Counter((*times_and_text(s), s.edited_text) for s in review.lost)
        assert Counter(kept(review)) + shown == made
