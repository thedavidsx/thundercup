"""Cuándo un tramo de habla lleva demasiado sin signos finales y qué aporta su segunda versión."""

import random

import pytest

from videoscriptio.domain.hallucination import Heard
from videoscriptio.domain.phrases import RawWord
from videoscriptio.domain.punctuation import (
    DRY_MS,
    DRY_WORDS,
    GROWTH,
    Difference,
    DryRun,
    has_final_mark,
    merge_punctuation,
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


@pytest.mark.parametrize(
    "text",
    ["Hola.", "¿Cómo?", "¡Sí!", "Bueno…", "cuesta 1.200.", "abre main.py. Y listo", "«ya está.»"],
)
def test_a_final_mark_is_a_period_a_question_an_exclamation_or_an_ellipsis(text):
    assert has_final_mark(text)


@pytest.mark.parametrize("text", ["", "hola", "uno, dos; tres: cuatro", "¿sin cerrar"])
def test_commas_and_an_open_question_are_not_final_marks(text):
    assert not has_final_mark(text)


TECHNICAL = [
    "usamos Python 3.11 en todos",  # versión
    "la cuota son 1.200 pesos",  # monto
    "subió 3.5 puntos el índice",  # decimal
    "edita main.py y config.json",  # archivos
    "está en github.com y docs.python.org",  # dominios
    "la API y el PDF del SLA",  # siglas sin punto
    "el Sr. Pérez y la Dra. Soto",  # abreviaturas
]


@pytest.mark.parametrize("text", TECHNICAL)
def test_a_dot_inside_a_word_does_not_close_a_sentence(text):
    assert not has_final_mark(text)
    assert score([say(text, 0)])[0] == 0


@pytest.mark.parametrize("term", TECHNICAL[:5])
def test_a_long_stretch_full_of_technical_terms_is_still_watched(term):
    """150 s sin una frase cerrada: los puntos de «3.11» o «main.py» no lo disimulan."""
    run = DryRun()
    for n in range(30):  # 30 segmentos de 5 s
        assert run.push(say(f" {term} y {sentence(n)}", 5 * n, 5.0)) == ()
    assert run.dry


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


# --- la segunda versión aporta signos, nunca palabras

SIGNS = ".,;:?!…¿¡\"'“”‘’«»()[]{}"


def heard(*texts: str, at_s: float = 0.0) -> list[Heard]:
    """Segmentos con palabras como las entrega el motor: con espacio inicial y 1 s cada una."""
    items, at = [], round(at_s * 1000)
    for text in texts:
        words = tuple(
            RawWord(at + i * 1000, at + i * 1000 + 800, f" {token}")
            for i, token in enumerate(text.split())
        )
        end = words[-1].end_ms if words else at
        items.append(Heard(at, end, "".join(w.text for w in words), words=words))
        at += max(1, len(words)) * 1000
    return items


def text_of(items) -> str:
    return "".join(w.text for h in items for w in h.words).strip()


def spoken(items) -> list[str]:
    """Las palabras dichas, sin signos ni mayúsculas: lo que ningún reintento puede tocar."""
    tokens = [t for h in items for t in "".join(w.text for w in h.words).split()]
    return [t.strip(SIGNS).lower() for t in tokens if t.strip(SIGNS)]


def times(items) -> list[tuple[int, int]]:
    return [(w.start_ms, w.end_ms) for h in items for w in h.words]


def merged(original: str, retry: str) -> str:
    before = heard(original)
    after = merge_punctuation(before, heard(retry)).heard
    assert spoken(after) == spoken(before) and times(after) == times(before)
    assert all(h.text == "".join(w.text for w in h.words) for h in after)
    return text_of(after)


def test_equal_words_take_the_signs_and_the_capitals_of_the_retry():
    original = "hola a todos hoy vemos el plan quién empieza"
    retry = "Hola a todos, hoy vemos el plan. ¿Quién empieza?"
    assert merged(original, retry) == retry


def test_the_retry_takes_away_nothing_that_was_already_there():
    assert merged("Hola, Ana. vamos", "hola ana, Vamos") == "Hola, Ana. Vamos"
    assert merged("uno dos. tres", "uno dos, tres") == "uno dos. tres"  # un punto no baja a coma
    assert merged("uno dos, tres", "uno dos. tres") == "uno dos. tres"  # y una coma sí sube
    assert merged('dijo "basta" ayer', "Dijo basta, ayer.") == 'Dijo "basta", ayer.'


@pytest.mark.parametrize(
    ("original", "retry", "expected"),
    [
        # negaciones
        ("no autoriza el pago", "Sí, autoriza el pago.", "no autoriza el pago."),
        ("we do not approve it", "We do now approve it.", "We do not approve it."),
        ("não vamos fechar hoje", "Nós vamos fechar hoje.", "não vamos fechar hoje."),
        # montos
        ("son 1.200 pesos en total", "Son 1.500 pesos en total.", "Son 1.200 pesos en total."),
        ("it costs $300 a month", "It costs $800 a month.", "It costs $300 a month."),
        ("custa R$ 300 por mês", "Custa R$ 800 por mês.", "Custa R$ 300 por mês."),
        # fechas
        ("vence el 3 de marzo", "Vence el 13 de marzo.", "Vence el 3 de marzo."),
        ("it ends on May 4th 2027", "It ends on May 14th, 2027.", "It ends on May 4th 2027."),
        ("começa em 2 de maio", "Começa em 20 de maio.", "Começa em 2 de maio."),
        # porcentajes
        ("creció un 12% este año", "Creció un 12 este año.", "Creció un 12% este año."),
        ("we kept 50 percent of it", "We kept 15 percent of it.", "We kept 50 percent of it."),
        ("subiu 7,5% no mês", "Subiu 7.5% no mês.", "Subiu 7,5% no mês."),
        # nombres y siglas
        ("habló Marcela con la SEC", "Habló Marcelo, con la SEP.", "Habló Marcela con la SEC"),
        ("ask John about the API", "Ask Joan about the APP.", "Ask John about the API"),
        ("a Inês enviou o IRS ontem", "A Ines enviou o IVA ontem.", "A Inês enviou o IRS ontem."),
        # una tilde distinta es otra palabra
        ("esta es la que está", "Está es la que esta.", "esta es la que está"),
    ],
)
def test_where_the_versions_differ_the_original_words_stay(original, retry, expected):
    assert merged(original, retry) == expected


@pytest.mark.parametrize("term", ["3.11", "1.200", "3,5", "main.py", "github.com", "EE.UU"])
def test_the_dots_and_commas_inside_a_word_are_not_touched(term):
    assert merged(f"usa {term} siempre", f"Usa {term}, siempre.") == f"Usa {term}, siempre."


def test_a_number_the_engine_split_in_two_words_is_never_broken_by_a_sign():
    words = (
        RawWord(0, 500, " usa"),
        RawWord(500, 800, " 3"),
        RawWord(800, 1200, ".11"),
        RawWord(1300, 1800, " veces"),
    )
    original = [Heard(0, 1800, " usa 3.11 veces", words=words)]
    result = merge_punctuation(original, heard("Usa 3. 11 veces.")).heard
    assert text_of(result) == "Usa 3.11 veces."
    assert [w.text for w in result[0].words] == [" Usa", " 3", ".11", " veces."]


def test_a_segment_that_came_as_one_single_piece_is_merged_word_by_word():
    whole = (RawWord(0, 4000, " hola a todos quién empieza"),)
    original = [Heard(0, 4000, whole[0].text, words=whole)]
    result = merge_punctuation(original, heard("Hola a todos. ¿Quién empieza?")).heard
    assert text_of(result) == "Hola a todos. ¿Quién empieza?"
    assert times(result) == [(0, 4000)]


def test_the_two_versions_may_cut_their_segments_differently():
    original = heard("hoy vemos el", "plan de marzo gracias")
    retry = heard("Hoy vemos el plan de marzo.", "Gracias.")
    result = merge_punctuation(original, retry).heard
    assert [h.text.strip() for h in result] == ["Hoy vemos el", "plan de marzo. Gracias."]
    assert [(h.start_ms, h.end_ms) for h in result] == [(h.start_ms, h.end_ms) for h in original]


def test_a_foreign_text_brings_nothing_even_if_it_shares_the_little_words():
    original = heard("la cuota de la sede no sube en el año y el pago sigue igual")
    retry = heard(
        "El río de la costa baja. En el verano, la gente de la ciudad camina por el borde y el "
        "puerto de la zona abre temprano. Los botes de colores salen a la mar."
    )
    result = merge_punctuation(original, retry)
    assert result.heard == tuple(original)
    assert result.differences  # y queda dicho que no coinciden


def test_less_than_half_of_the_words_in_common_brings_nothing():
    assert merged("uno dos tres cuatro", "Uno, dos. Cinco seis.") == "Uno, dos. tres cuatro"  # 2/4
    assert merged("uno dos tres cuatro", "Uno, cinco seis siete.") == "uno dos tres cuatro"  # 1/4
    long_retry = "Uno, dos. tres cuatro y muchas más cosas que nadie dijo nunca jamás aquí."
    assert merged("uno dos tres cuatro", long_retry) == "uno dos tres cuatro"  # 4 de 14


def test_the_differences_come_back_with_the_time_of_the_original_words():
    original = heard("no autoriza el pago de marzo", at_s=60)
    result = merge_punctuation(original, heard("Sí autoriza el pago de marzo hoy."))
    assert result.differences == (
        Difference(60_000, 60_800, "no", "Sí"),
        Difference(65_800, 65_800, "", "hoy."),
    )


def test_nothing_to_merge_changes_nothing():
    original = heard("hola a todos")
    assert merge_punctuation(original, []).heard == tuple(original)
    assert merge_punctuation(original, original).heard == tuple(original)
    assert merge_punctuation(original, original).differences == ()
    assert merge_punctuation([], heard("Hola.")).heard == ()


VOCABULARY = ["no", "sí", "el", "de", "3.11", "1.200", "50%", "$30", "main.py", "Ana", "SEC", "año"]
FOREIGN = ["río", "costa", "puerto", "verano", "gente", "bote"]
LOOSE = ["...", "—", "%", "¿"]


def random_version(rng: random.Random, vocabulary: list[str]) -> list[str]:
    texts = []
    for _ in range(rng.randint(0, 4)):
        tokens = []
        for _ in range(rng.randint(0, 9)):
            token = rng.choice(vocabulary + LOOSE)
            if rng.random() < 0.4:
                token = rng.choice(["¿", "¡", '"', "(", ""]) + token.capitalize()
                token += rng.choice([".", ",", "?", "!", "…", ";", ':"', ")", ""])
            tokens.append(token)
        texts.append(" ".join(tokens))
    return texts


@pytest.mark.parametrize("seed", range(20))
def test_for_any_pair_of_texts_the_words_are_the_original_ones_in_order(seed):
    rng = random.Random(seed)
    for _ in range(100):
        original = heard(*random_version(rng, VOCABULARY))
        retry_words = VOCABULARY if rng.random() < 0.8 else FOREIGN
        retry = heard(*random_version(rng, retry_words))
        result = merge_punctuation(original, retry).heard
        assert spoken(result) == spoken(original)
        assert times(result) == times(original)
        assert [(h.start_ms, h.end_ms) for h in result] == [
            (h.start_ms, h.end_ms) for h in original
        ]
        assert [len(h.words) for h in result] == [len(h.words) for h in original]
        assert score(result) >= (score(original)[0], 0)  # ningún signo final se pierde


@pytest.mark.parametrize("seed", range(5))
def test_for_any_foreign_text_the_original_comes_back_identical(seed):
    rng = random.Random(seed)
    for _ in range(100):
        original = heard(*random_version(rng, VOCABULARY))
        retry = heard(*(t.upper() for t in random_version(rng, FOREIGN)))
        # los signos sueltos no son palabras: un texto ajeno no comparte ninguna
        assert merge_punctuation(original, retry).heard == tuple(original)
