"""Ejemplo de estilo, palabras propias y guardia de continuidad (funciones puras)."""

import pytest

from videoscriptio.domain.hallucination import ContinuityGuard, Heard, compression_ratio
from videoscriptio.domain.phrases import PAUSE_MS
from videoscriptio.domain.voice_prompt import (
    ECHO_WORDS,
    EXAMPLES,
    MAX_NAMES_CHARS,
    clean_names,
    echoes_example,
    example_for,
    fit_prompt,
)

ES = EXAMPLES["es"]


def tokens(text: str) -> int:
    return len(text.split())


# --- ejemplo y palabras propias


def test_there_is_an_example_per_supported_language_and_none_for_the_rest():
    assert {"es", "en", "pt"} <= set(EXAMPLES)
    assert example_for("es") == ES
    assert example_for("ja") == "" and example_for(None) == ""


def test_the_example_is_well_punctuated():
    for example in EXAMPLES.values():
        assert example.count(",") >= 3 and ":" in example and "?" in example


def test_example_and_names_both_fit_and_the_example_is_last():
    prompt = fit_prompt(ES, "Marcela Soto, ACME, VideoScriptio", tokens, limit=80)
    assert prompt.endswith(ES)
    assert prompt.startswith("Marcela Soto, ACME, VideoScriptio")
    assert tokens(prompt) <= 80


def test_long_names_are_trimmed_by_whole_words_and_never_displace_the_example():
    names = " ".join(f"Nombre{i}" for i in range(500))
    prompt = fit_prompt(ES, names, tokens, limit=60)
    assert prompt.endswith(ES)
    assert tokens(prompt) <= 60
    assert prompt.split()[0] == "Nombre0"
    assert all(word.startswith("Nombre") for word in prompt.split()[: -tokens(ES)])


def test_without_names_it_is_just_the_example():
    assert fit_prompt(ES, "", tokens, limit=80) == ES


def test_without_room_the_names_give_way_not_the_example():
    assert fit_prompt(ES, "ACME", tokens, limit=tokens(ES) + 1) == ES


def test_without_an_example_the_names_still_go():
    assert fit_prompt("", "ACME Corp", tokens, limit=10) == "ACME Corp"


def test_names_are_one_short_clean_line():
    assert clean_names("  Ana\n\tPérez ‮, ACME ") == "Ana Pérez , ACME"
    assert len(clean_names("x" * 1000)) == MAX_NAMES_CHARS


# --- eco del ejemplo


def test_the_example_is_recognized_even_inside_other_text_or_without_accents_and_signs():
    assert echoes_example(ES, ES)
    assert echoes_example("Gracias. " + ES.upper().replace(",", ""), ES)
    assert echoes_example("ya cargue la carpeta azul aunque falta", ES)


def test_ordinary_speech_is_not_an_echo():
    assert not echoes_example("Hola, esto es una prueba de la reunión.", ES)
    assert not echoes_example("Disculpen la demora", ES)  # cinco palabras: menos que el umbral
    assert not echoes_example("", ES) and not echoes_example(ES, "")


def test_the_threshold_is_not_arbitrary_text():
    assert ECHO_WORDS >= 5


# --- continuidad


def say(text: str, at: int, **extra) -> Heard:
    return Heard(at * 1000, at * 1000 + 900, text, **extra)


def feed(items):
    guard, settled, redo = ContinuityGuard(), [], []
    for item in items:
        verdict = guard.push(item)
        settled += verdict.settled
        if verdict.redo:
            redo.append(verdict.redo)
    return settled + list(guard.flush()), redo


def test_normal_speech_passes_through_in_order_and_complete():
    items = [say(f"frase {n}", n) for n in range(8)]
    settled, redo = feed(items)
    assert settled == items and redo == []


def test_three_equal_texts_in_a_row_are_a_loop():
    items = [say("Buenas.", 0), say("Gracias.", 1), say("Gracias", 2), say("¡Gracias!", 3)]
    settled, redo = feed(items)
    assert redo == [(1000, 3900)]
    assert settled == [items[0]]


def test_two_repetitions_are_not_a_loop():
    items = [say("Sí.", 0), say("Sí.", 1), say("Claro.", 2)]
    assert feed(items) == (items, [])


def said(*starts: int, lasting: int = 1_000) -> list[Heard]:
    """El mismo texto en cada uno de esos segundos."""
    return [Heard(s * 1000, s * 1000 + lasting, "De acuerdo.") for s in starts]


# Cada fila: los tramos de audio (uno por corte, cada uno con su guardia) y lo que se vuelve a
# transcribir, como intervalos en milisegundos.
REPETITIONS = {
    "separadas-30-s": ([said(0, 30, 60)], []),
    "cada-20-s-por-10-min": ([said(*range(0, 600, 20), lasting=600)], []),
    "seguidas": ([said(0, 1, 2)], [(0, 3_000)]),
    "bucle-largo": ([said(*range(30))], [(s * 1000, (s + 3) * 1000) for s in range(0, 30, 3)]),
    "empieza-tras-una-pausa": ([said(0, 30, 31, 32)], [(30_000, 33_000)]),
    # El corte de 20 min separa la guardia: las dos de antes no se suman a las tres de después.
    "partido-por-el-corte": (
        [said(1198, 1199), said(1200, 1201, 1202)],
        [(1_200_000, 1_203_000)],
    ),
}


@pytest.mark.parametrize("row", REPETITIONS)
def test_only_repetitions_without_a_pause_are_a_loop(row):
    stretches, expected = REPETITIONS[row]
    results = [feed(items) for items in stretches]
    redone = [span for _, redo in results for span in redo]
    measured = len(redone), sum(end - start for start, end in redone) / 1000
    assert measured == (len(expected), sum(end - start for start, end in expected) / 1000)
    assert redone == expected
    # lo que no se vuelve a transcribir sale completo y en orden
    assert [h for settled, _ in results for h in settled] == [
        h
        for items in stretches
        for h in items
        if not any(start <= h.start_ms < end for start, end in expected)
    ]


@pytest.mark.parametrize(
    ("silence_ms", "loops"),
    [(0, True), (PAUSE_MS - 1, True), (PAUSE_MS, False)],
    ids=["sin-silencio", "bajo-la-pausa", "una-pausa"],
)
def test_the_pause_that_separates_repetitions_is_the_one_that_ends_a_phrase(silence_ms, loops):
    items = [Heard(n * (500 + silence_ms), n * (500 + silence_ms) + 500, "Sí.") for n in range(3)]
    assert bool(feed(items)[1]) is loops


def test_a_pause_restarts_the_count():
    items = said(0, 1, 30, 31)
    assert feed(items) == (items, [])


def test_text_over_silence_is_flagged_at_once():
    guard = ContinuityGuard()
    verdict = guard.push(say("Suscríbete al canal", 4, no_speech_prob=0.9, avg_logprob=-1.4))
    assert verdict.redo == (4000, 4900) and verdict.settled == ()


def test_low_confidence_alone_or_silence_alone_is_not_enough():
    assert feed([say("hola", 0, no_speech_prob=0.9, avg_logprob=-0.2)]) == (
        [say("hola", 0, no_speech_prob=0.9, avg_logprob=-0.2)],
        [],
    )
    assert feed([say("hola", 0, no_speech_prob=0.1, avg_logprob=-2.0)])[1] == []


def test_a_text_that_compresses_too_well_is_flagged():
    text = "no no no no no no no no no no no no no no no no no no no no no no no no"
    assert compression_ratio(text) > 2.4
    assert feed([say(text, 0)])[1] == [(0, 900)]
    assert feed([say("una frase normal y corriente sin nada raro en ella", 0)])[1] == []


def test_after_a_redo_the_guard_starts_clean():
    guard = ContinuityGuard()
    for n in range(3):
        verdict = guard.push(say("igual", n))
    assert verdict.redo is not None
    assert guard.push(say("otra", 5)).redo is None
    assert [h.text for h in guard.flush()] == ["otra"]


@pytest.mark.parametrize("count", [0, 1, 2])
def test_flush_returns_what_was_held(count):
    guard = ContinuityGuard()
    for n in range(count):
        guard.push(say(f"t{n}", n))
    assert len(guard.flush()) == count
    assert guard.flush() == ()
