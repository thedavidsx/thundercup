"""Texto para una IA: mismas palabras que Revisar, en párrafos con el tiempo al comienzo."""

from dataclasses import replace

from videoscriptio.application.exports.ai_text import (
    PARAGRAPH_CHARS,
    PARAGRAPH_GAP_MS,
    build_ai_text,
)
from videoscriptio.application.synchronization.review import Review
from videoscriptio.domain.job import JobResult
from videoscriptio.domain.segments import RawSegment, Segment, normalize


def seg(number, start_s, end_s, text, edited=None):
    return Segment(f"s{number:06d}", start_s * 1000, end_s * 1000, text, edited)


def words(text):
    return text.replace("[", " ").replace("]", " ").split()


def test_consecutive_phrases_share_a_paragraph_that_opens_with_its_time():
    text = build_ai_text([seg(1, 5, 8, "Hola a todos."), seg(2, 8, 12, "Empezamos hoy.")])
    assert text == "[00:05] Hola a todos. Empezamos hoy."


def test_a_clear_pause_opens_another_paragraph():
    gap = PARAGRAPH_GAP_MS // 1000
    text = build_ai_text([seg(1, 0, 4, "Primera idea."), seg(2, 4 + gap, 9, "Otra idea.")])
    assert text == f"[00:00] Primera idea.\n\n[00:0{4 + gap}] Otra idea."


def test_a_long_paragraph_closes_at_the_end_of_a_sentence():
    sentence = "Esta es una frase de relleno bastante larga para llenar el párrafo. "
    count = PARAGRAPH_CHARS // len(sentence) + 2
    segments = [seg(n, n * 4, n * 4 + 4, sentence.strip()) for n in range(count)]
    paragraphs = build_ai_text(segments).split("\n\n")
    assert len(paragraphs) == 2
    assert all(p.rstrip().endswith(".") for p in paragraphs)


def test_a_paragraph_never_closes_in_the_middle_of_a_sentence():
    unfinished = "una frase que sigue y sigue sin punto " * 20
    segments = [seg(1, 0, 5, unfinished.strip()), seg(2, 5, 9, "y por fin termina.")]
    assert "\n\n" not in build_ai_text(segments)


def test_the_text_has_exactly_the_words_of_review_with_the_corrections():
    review = Review(
        JobResult(
            segments=normalize(
                [
                    RawSegment(0, 4000, "ola buenas tardes."),
                    RawSegment(4000, 9000, "hoy vemos el presupuesto."),
                    RawSegment(30_000, 34_000, "Gracias por venir."),
                ],
                60_000,
            )
        )
    )
    review.edit("s000001", "Hola, buenas tardes.")
    shown = [segment.text for segment in review.segments]
    copied = build_ai_text(review.segments)
    body = [w for paragraph in copied.split("\n\n") for w in paragraph.split(" ", 1)[1].split()]
    assert body == " ".join(shown).split()
    assert "Hola," in copied and "ola" not in copied.split()


def test_nothing_but_text_and_times_comes_out():
    text = build_ai_text([seg(1, 0, 3, "Uno."), seg(2, 20, 25, "Dos.")])
    assert text == "[00:00] Uno.\n\n[00:20] Dos."
    assert "![" not in text and "png" not in text.lower() and "#" not in text


def test_a_video_of_an_hour_or_more_uses_hours_everywhere():
    text = build_ai_text([seg(1, 5, 9, "Empieza."), seg(2, 3700, 3710, "Termina.")])
    assert text.startswith("[00:00:05]") and "[01:01:40]" in text
    assert build_ai_text([seg(1, 5, 9, "Corto.")], duration_ms=3_600_000).startswith("[00:00:05]")


def test_phrases_corrected_to_nothing_are_skipped_and_empty_gives_nothing():
    assert build_ai_text([]) == ""
    assert build_ai_text([replace(seg(1, 0, 3, "algo"), edited_text="  ")]) == ""
    text = build_ai_text([replace(seg(1, 0, 3, "algo"), edited_text=""), seg(2, 4, 6, "Sí.")])
    assert text == "[00:04] Sí."


def test_segments_out_of_order_come_out_in_time_order():
    text = build_ai_text([seg(2, 5, 8, "Segunda."), seg(1, 0, 4, "Primera.")])
    assert text == "[00:00] Primera. Segunda."
