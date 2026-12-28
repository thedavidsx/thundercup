"""Cuándo un tramo de habla lleva demasiado sin signos finales y cuándo su segunda versión sirve."""

import pytest

from videoscriptio.domain.hallucination import Heard
from videoscriptio.domain.punctuation import (
    DRY_MS,
    DRY_WORDS,
    GROWTH,
    DryRun,
    has_final_mark,
    is_better,
    score,
    word_count,
)


def say(text: str, at_s: float, seconds: float = 4.0) -> Heard:
    return Heard(round(at_s * 1000), round((at_s + seconds) * 1000), text)


def sentence(n: int, mark: str = "") -> str:
    return " ".join(f"p{n}x{i}" for i in range(8)) + mark


def dry_stretch(run: DryRun, start_s: float = 0.0, segments: int = 16) -> None:
    """16 segmentos de 8 palabras y 4 s: 64 s y 128 palabras, ninguno con un signo final."""
    for n in range(segments):
        assert run.push(say(sentence(n), start_s + 4 * n)) == ()


@pytest.mark.parametrize("text", ["Hola.", "¿Cómo?", "¡Sí!", "Bueno…", "Sr. Pérez dijo"])
def test_a_final_mark_is_a_period_a_question_an_exclamation_or_an_ellipsis(text):
    assert has_final_mark(text)


@pytest.mark.parametrize("text", ["", "hola", "uno, dos; tres: cuatro", "¿sin cerrar"])
def test_commas_and_an_open_question_are_not_final_marks(text):
    assert not has_final_mark(text)


def test_the_score_counts_final_marks_first_and_then_the_others():
    items = [say("Uno, dos. Tres? ", 0), say("Cuatro; cinco: seis!", 4)]
    assert score(items) == (3, 3)
    assert score([say("sin nada", 0)]) == (0, 0)
    assert score([say("a, b, c, d", 0)]) > score([say("a, b", 0)])
    assert score([say("a.", 0)]) > score([say("a, b, c, d, e, f", 0)])  # un punto pesa más
    assert word_count(items) == 6


def test_well_punctuated_speech_never_accumulates():
    run = DryRun()
    for n in range(40):
        released = run.push(say(sentence(n, "."), 4 * n))
        assert len(released) == 1 and not run.dry


def test_a_sentence_that_closes_releases_everything_held_in_order():
    run = DryRun()
    first, second, third = say(sentence(0), 0), say(sentence(1), 4), say(sentence(2, "."), 8)
    assert run.push(first) == () and run.push(second) == ()
    assert run.push(third) == (first, second, third)
    assert run.take() == ()


def test_a_minute_of_speech_without_a_final_mark_is_dry_but_not_before():
    run = DryRun()
    for n in range(14):
        run.push(say(sentence(n), 4 * n))
    assert not run.dry  # 56 s
    run.push(say(sentence(14), 56))
    assert run.dry  # 60 s y 120 palabras
    assert DRY_MS == 60_000


def test_a_long_stretch_with_few_words_is_not_dry():
    run = DryRun()
    for n in range(20):
        run.push(say("mm", 5 * n, 4.0))  # casi nada dicho en 100 s
    assert not run.dry
    assert DRY_WORDS > 40


def test_take_hands_over_the_stretch_and_starts_clean():
    run = DryRun()
    dry_stretch(run)
    assert run.dry
    held = run.take()
    assert len(held) == 16 and not run.dry and run.take() == ()


def test_a_useless_retry_asks_for_a_stretch_twice_as_long_next_time():
    run = DryRun()
    dry_stretch(run)
    run.take()
    run.retried(improved=False)
    dry_stretch(run, start_s=64.0, segments=16)
    assert not run.dry  # otros 64 s ya no alcanzan
    for n in range(16, 32):
        run.push(say(sentence(n), 64 + 4 * n))
    assert run.dry  # 128 s
    run.take()
    run.retried(improved=False)
    assert GROWTH == 2


def test_a_retry_that_helps_or_a_closed_sentence_goes_back_to_the_first_length():
    run = DryRun()
    dry_stretch(run)
    run.take()
    run.retried(improved=False)
    run.retried(improved=True)
    dry_stretch(run, start_s=100.0)
    assert run.dry
    run.take()
    run.retried(improved=False)
    run.push(say(sentence(99, "."), 200.0))  # el hablante vuelve a puntuar
    dry_stretch(run, start_s=204.0)
    assert run.dry


def test_a_second_version_is_better_when_it_punctuates_more_with_about_the_same_words():
    old = [say(sentence(0) + " " + sentence(1), 0)]
    new = [say(sentence(0, ".") + " " + sentence(1, "."), 0)]
    assert is_better(old, new) and not is_better(new, old)
    assert not is_better(old, old)  # empatar no cambia nada


def test_a_second_version_that_lost_or_invented_words_is_not_better_even_if_it_punctuates():
    old = [say(" ".join(f"w{i}" for i in range(100)), 0)]
    fewer = [say(" ".join(f"w{i}" for i in range(50)) + ".", 0)]
    more = [say(" ".join(f"w{i}" for i in range(160)) + ".", 0)]
    assert not is_better(old, fewer) and not is_better(old, more)
    assert not is_better(old, [])
    assert not is_better([], [say("hola.", 0)])
