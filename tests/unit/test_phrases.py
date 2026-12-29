"""Frases completas: se corta en puntuación o pausa y el texto unido no cambia."""

import random

import pytest

from videoscriptio.domain.phrases import MAX_CHARS, PAUSE_MS, RawWord, ends_sentence, group_phrases


def speak(
    text: str, start_ms: int = 0, gap_ms: int = 60, word_ms: int = 300, lead: str = ""
) -> list[RawWord]:
    """Palabras con el espacio inicial que pone el motor (la primera, sin él salvo `lead`)."""
    words, clock = [], start_ms
    for number, token in enumerate(text.split()):
        words.append(
            RawWord(clock, clock + word_ms, f"{lead}{token}" if number == 0 else f" {token}")
        )
        clock += word_ms + gap_ms
    return words


def texts(phrases):
    return [phrase.text.strip() for phrase in phrases]


def test_it_cuts_at_final_punctuation_not_at_the_engine_segment():
    words = speak("Hola, buenas tardes. Hoy vemos tres puntos: uno, dos y tres. ¿Quedó claro?")
    assert texts(group_phrases(words)) == [
        "Hola, buenas tardes.",
        "Hoy vemos tres puntos: uno, dos y tres.",
        "¿Quedó claro?",
    ]


def test_the_joined_text_is_exactly_the_engines_text():
    words = speak("Primero esto. Luego aquello, y después lo otro sin punto")
    assert "".join(p.text for p in group_phrases(words)) == "".join(w.text for w in words)


def test_a_clear_pause_cuts_even_without_a_period():
    first = speak("entonces lo dejamos así")
    second = speak("bueno vamos con el siguiente", start_ms=first[-1].end_ms + PAUSE_MS)
    assert texts(group_phrases(first + second)) == [
        "entonces lo dejamos así",
        "bueno vamos con el siguiente",
    ]


def test_a_short_pause_does_not_cut_a_phrase():
    first = speak("esto sigue")
    second = speak("sin cortarse aquí.", start_ms=first[-1].end_ms + PAUSE_MS - 1, lead=" ")
    assert texts(group_phrases(first + second)) == ["esto sigue sin cortarse aquí."]


def test_the_phrase_takes_its_times_from_its_first_and_last_word():
    phrase = group_phrases(speak("Una dos tres.", start_ms=5_000))[0]
    assert (phrase.start_ms, phrase.end_ms) == (5_000, 5_000 + 2 * 360 + 300)


@pytest.mark.parametrize(
    "text",
    ["Hable con la Dra. Pérez hoy.", "Llegó el Sr. Soto temprano.", "Costó 3.5 millones."],
)
def test_abbreviations_and_decimals_do_not_end_a_sentence(text):
    assert texts(group_phrases(speak(text))) == [text]


def test_ellipsis_in_the_middle_does_not_cut_but_a_question_does():
    assert not ends_sentence("bueno...")
    assert ends_sentence("¿verdad?") and ends_sentence("listo.") and ends_sentence("sí!»")
    assert not ends_sentence("hola,")


def test_an_endless_phrase_is_cut_at_a_comma_not_in_the_middle():
    body = " ".join(["palabra"] * 14)
    text = f"{body}, y después seguimos con {body}, y al final cerramos con {body} sin punto"
    phrases = group_phrases(speak(text))
    assert len(phrases) > 1
    assert all(len(p.text) <= MAX_CHARS + 20 for p in phrases)
    assert all(p.text.rstrip().endswith(",") for p in phrases[:-1])


def test_an_endless_phrase_without_commas_is_cut_at_the_widest_pause():
    words = speak(" ".join(["largo"] * 50))
    cut_after = 30
    shifted = [
        RawWord(
            w.start_ms + (700 if i > cut_after else 0),
            w.end_ms + (700 if i > cut_after else 0),
            w.text,
        )
        for i, w in enumerate(words)
    ]
    first = group_phrases(shifted)[0]
    assert first.text.count("largo") == cut_after + 1


def test_an_endless_phrase_without_commas_or_pauses_is_still_bounded():
    phrases = group_phrases(speak(" ".join(["largo"] * 200), gap_ms=0))
    assert len(phrases) > 3
    assert all(len(p.text) <= MAX_CHARS + 10 for p in phrases)


def test_empty_words_and_nothing_at_all():
    assert group_phrases([]) == ()
    assert group_phrases([RawWord(0, 10, "  ")]) == ()


def test_a_zero_length_word_still_gives_a_visible_phrase():
    phrase = group_phrases([RawWord(500, 500, "Sí.")])[0]
    assert phrase.end_ms > phrase.start_ms


def test_words_out_of_order_are_sorted_by_time():
    words = speak("uno dos tres.")
    assert texts(group_phrases(reversed(words))) == ["uno dos tres."]


def test_text_is_never_lost_whatever_the_input():
    """Propiedad: con puntuación y pausas al azar nada se pierde ni se repite."""
    generator = random.Random(11)
    pieces = ["hola", "mundo,", "esto.", "¿cómo?", "va", "bien;", "y", "Dr.", "listo..."]
    for _ in range(300):
        words, clock = [], 0
        for _ in range(generator.randint(1, 120)):
            clock += generator.choice([0, 0, 50, 500, 1500, 4000])
            token = generator.choice(pieces)
            words.append(RawWord(clock, clock + 200, f" {token}"))
            clock += 200
        joined = "".join(p.text for p in group_phrases(words))
        assert joined == "".join(w.text for w in words)
