"""Lógica del proceso de voz con un motor simulado: estilo, eco, continuidad e idioma."""

import json
from types import SimpleNamespace

import numpy as np
import pytest

from videoscriptio.domain.voice_prompt import EXAMPLES
from videoscriptio.infrastructure.transcription.worker import (
    DETECT_SEGMENTS,
    PROMPT_TOKENS,
    RATE,
    Settings,
    Voice,
    heard_from,
    load_settings,
)

SECOND = np.zeros(RATE, dtype=np.float32)


def word(text, start, end):
    return SimpleNamespace(word=text, start=start, end=end)


def segment(text, start, end, words=None, no_speech=0.0, logprob=-0.2):
    if words is None:
        words = [word(text, start, end)]
    return SimpleNamespace(
        text=text, start=start, end=end, words=words, no_speech_prob=no_speech, avg_logprob=logprob
    )


class FakeEngine:
    """Responde con lo que se le programe, en el orden en que se le pide."""

    def __init__(self, answers, multilingual=True, language="es"):
        self.answers, self.calls, self.detections = list(answers), [], []
        self.model = SimpleNamespace(is_multilingual=multilingual)
        self.hf_tokenizer = SimpleNamespace(
            encode=lambda text, add_special_tokens: SimpleNamespace(ids=text.split())
        )
        self._language = language

    def transcribe(self, samples, **options):
        self.calls.append((len(samples), options))
        answer = self.answers.pop(0) if self.answers else []
        return iter(answer), SimpleNamespace(language=options["language"])

    def detect_language(self, samples, **options):
        self.detections.append(options)
        if isinstance(self._language, Exception):
            raise self._language
        return self._language, 0.9, []


def run(engine, settings, seconds=60):
    voice = Voice(engine, settings)
    heard = []
    samples = np.zeros(seconds * RATE, dtype=np.float32)
    if voice.choose_language(samples):
        voice.chunk(samples, 0, heard.append)
    return voice, heard


# --- ajustes


def test_settings_come_from_a_file_and_are_validated(tmp_path):
    path = tmp_path / "voz.json"
    path.write_text(json.dumps({"language": "es", "threads": 4, "hotwords": " Ana \n Pérez "}))
    assert load_settings(str(path)) == Settings("es", 4, "Ana Pérez", True, False, False)
    path.write_text(json.dumps({"language": "es", "threads": 4, "opening": True}))
    assert load_settings(str(path)).opening is True
    path.write_text(json.dumps({"language": None, "threads": 999, "hotwords": "x" * 900}))
    loaded = load_settings(str(path))
    assert loaded.language is None and loaded.threads == 64 and len(loaded.hotwords) == 200
    for bad in ({"language": "es; rm", "threads": 1}, {"language": 7, "threads": 1}):
        path.write_text(json.dumps(bad))
        with pytest.raises(ValueError):
            load_settings(str(path))


# --- palabras y texto


def test_words_are_kept_only_when_they_join_into_the_engines_text():
    good = segment("Hola, mundo.", 1.0, 2.0, [word("Hola,", 1.0, 1.4), word(" mundo.", 1.5, 2.0)])
    heard = heard_from(good, shift_ms=10_000)
    assert [(w.start_ms, w.text) for w in heard.words] == [(11_000, "Hola,"), (11_500, " mundo.")]
    bad = segment("Hola, mundo.", 1.0, 2.0, [word("Hola", 1.0, 1.4)])
    fallback = heard_from(bad, shift_ms=0)
    assert [(w.start_ms, w.end_ms, w.text) for w in fallback.words] == [
        (1000, 2000, "Hola, mundo.")
    ]
    assert (
        heard_from(segment("Sin palabras.", 0.0, 1.0, words=[]), 0).words[0].text == "Sin palabras."
    )


# --- ejemplo de estilo y palabras propias


def test_the_prompt_carries_the_example_and_the_names_and_reaches_every_window():
    engine = FakeEngine([[segment("Listo.", 0.0, 1.0)]])
    voice, heard = run(engine, Settings("es", 2, hotwords="ACME, Marcela Soto"))
    prompt = engine.calls[0][1]["hotwords"]
    assert prompt.startswith("ACME, Marcela Soto") and prompt.endswith(EXAMPLES["es"])
    assert len(engine.hf_tokenizer.encode(" " + prompt, add_special_tokens=False).ids) <= (
        PROMPT_TOKENS + 1
    )
    assert engine.calls[0][1]["language"] == "es"
    assert engine.calls[0][1]["condition_on_previous_text"] is False
    assert [h.text for h in heard] == ["Listo."] and voice.language == "es"


def test_without_style_only_the_names_go_and_without_either_nothing():
    engine = FakeEngine([[], []])
    run(engine, Settings("es", 2, hotwords="ACME", style=False))
    assert engine.calls[0][1]["hotwords"] == "ACME"
    run(engine, Settings("es", 2, style=False))
    assert engine.calls[1][1]["hotwords"] is None


def test_the_opening_example_goes_as_initial_prompt_and_never_in_the_names():
    engine = FakeEngine([[segment("Listo.", 0.0, 1.0)]])
    _, heard = run(engine, Settings("es", 2, hotwords="ACME, Marcela", style=True, opening=True))
    options = engine.calls[0][1]
    assert options["initial_prompt"] == EXAMPLES["es"]
    assert options["hotwords"] == "ACME, Marcela"  # solo las palabras propias, sin el ejemplo
    assert [h.text for h in heard] == ["Listo."]


def test_without_the_opening_there_is_no_initial_prompt():
    engine = FakeEngine([[], []])
    run(engine, Settings("es", 2))
    run(engine, Settings("es", 2, style=False))
    assert [options["initial_prompt"] for _, options in engine.calls] == [None, None]


def test_the_opening_example_is_also_filtered_out_of_the_output():
    echo = segment(EXAMPLES["es"], 3.0, 9.0)
    real = segment("Entonces empezamos.", 10.0, 12.0)
    engine = FakeEngine([[echo, real]])
    _, heard = run(engine, Settings("es", 2, style=False, opening=True))
    assert [h.text for h in heard] == ["Entonces empezamos."]


def test_the_opening_example_goes_again_whenever_a_stretch_restarts_without_context():
    loop = [segment("Gracias.", t, t + 1.0) for t in (10.0, 11.0, 12.0)]
    engine = FakeEngine(
        [
            [segment("Empezamos.", 0.0, 5.0), *loop],
            [segment("Y así sigue.", 0.5, 3.0)],
            [segment("Cerramos.", 1.0, 2.0)],
        ]
    )
    _, heard = run(engine, Settings("es", 2, style=False, continuity=True, opening=True))
    assert [options["condition_on_previous_text"] for _, options in engine.calls] == [
        True,
        False,
        True,
    ]
    assert all(options["initial_prompt"] == EXAMPLES["es"] for _, options in engine.calls)
    assert all(options["hotwords"] is None for _, options in engine.calls)
    assert [h.text for h in heard] == ["Empezamos.", "Y así sigue.", "Cerramos."]


def test_a_language_without_example_still_takes_the_names():
    engine = FakeEngine([[]])
    run(engine, Settings("ja", 2, hotwords="ACME"))
    assert engine.calls[0][1]["hotwords"] == "ACME"


def test_the_example_never_comes_out_even_over_silence():
    echo = segment(EXAMPLES["es"], 3.0, 9.0)
    partial = segment("Disculpen la demora: ya cargué la carpeta azul", 10.0, 12.0)
    real = segment("Entonces empezamos la reunión.", 13.0, 15.0)
    engine = FakeEngine([[echo, partial, real]])
    _, heard = run(engine, Settings("es", 2))
    assert [h.text for h in heard] == ["Entonces empezamos la reunión."]


def test_text_over_a_silence_is_dropped_but_a_confident_one_is_kept():
    engine = FakeEngine(
        [[segment("Suscríbete", 1.0, 2.0, no_speech=0.9, logprob=-1.5), segment("Hola.", 3.0, 4.0)]]
    )
    _, heard = run(engine, Settings("es", 2))
    assert [h.text for h in heard] == ["Hola."]


# --- idioma


def test_in_automatic_the_language_looks_at_several_stretches_of_voice():
    engine = FakeEngine([[segment("Hello.", 0.0, 1.0)]], language="en")
    voice, _ = run(engine, Settings(None, 2))
    assert engine.detections[0]["language_detection_segments"] == DETECT_SEGMENTS > 1
    assert engine.detections[0]["vad_filter"] is True
    assert voice.language == "en"
    assert engine.calls[0][1]["language"] == "en"
    assert engine.calls[0][1]["hotwords"].endswith(EXAMPLES["en"])


def test_a_chosen_language_is_never_detected():
    engine = FakeEngine([[]])
    run(engine, Settings("pt", 2))
    assert engine.detections == []


def test_a_stretch_without_voice_waits_for_the_next_one_to_decide_the_language():
    engine = FakeEngine([], language=ValueError("sin voz"))
    voice, heard = run(engine, Settings(None, 2))
    assert voice.language is None and heard == [] and engine.calls == []
    engine._language = "es"
    assert voice.choose_language(SECOND) and voice.language == "es"


def test_an_english_only_model_does_not_detect():
    engine = FakeEngine([[]], multilingual=False)
    voice, _ = run(engine, Settings(None, 2))
    assert voice.language == "en" and engine.detections == []


# --- continuidad


def test_without_continuity_each_window_goes_without_context():
    engine = FakeEngine([[segment("Uno.", 0.0, 1.0), segment("Dos.", 2.0, 3.0)]])
    _, heard = run(engine, Settings("es", 2, continuity=False))
    assert [h.text for h in heard] == ["Uno.", "Dos."] and len(engine.calls) == 1


def test_with_continuity_a_loop_is_transcribed_again_without_context():
    loop = [segment("Gracias.", t, t + 1.0) for t in (10.0, 11.0, 12.0)]
    engine = FakeEngine(
        [
            [segment("Empezamos.", 0.0, 5.0), *loop, segment("nunca llega", 20.0, 21.0)],
            [segment("Y así sigue la reunión.", 0.5, 3.0)],  # el tramo repetido, de nuevo
            [segment("Cerramos.", 1.0, 2.0)],  # lo que viene después, con contexto limpio
        ]
    )
    _, heard = run(engine, Settings("es", 2, continuity=True))
    contexts = [options["condition_on_previous_text"] for _, options in engine.calls]
    assert contexts == [True, False, True]
    assert [h.text for h in heard] == ["Empezamos.", "Y así sigue la reunión.", "Cerramos."]
    # el tramo se retoma donde terminó el bucle y los tiempos son los del video
    assert heard[1].start_ms == 10_000
    assert engine.calls[2][0] == 60 * RATE - 13 * RATE


def test_with_continuity_repetitions_apart_are_one_pass_and_come_out_complete():
    apart = [segment("De acuerdo.", t, t + 1.0) for t in (0.0, 30.0, 58.0)]
    engine = FakeEngine([apart])
    _, heard = run(engine, Settings("es", 2, continuity=True))
    assert len(engine.calls) == 1  # nada se vuelve a transcribir
    assert [(h.start_ms, h.text) for h in heard] == [
        (0, "De acuerdo."),
        (30_000, "De acuerdo."),
        (58_000, "De acuerdo."),
    ]


def test_with_continuity_normal_speech_is_one_pass_and_in_order():
    engine = FakeEngine([[segment(f"Frase {n}.", n, n + 0.9) for n in range(6)]])
    _, heard = run(engine, Settings("es", 2, continuity=True))
    assert [h.text for h in heard] == [f"Frase {n}." for n in range(6)]
    assert len(engine.calls) == 1 and engine.calls[0][1]["condition_on_previous_text"] is True


REFERENCE = [(f" p{n}", n + 0.1, n + 0.9) for n in range(30)]  # una palabra por segundo
PER_SEGMENT = 2


class SpeechEngine:
    """Oye la referencia como un motor real: toda palabra que asoma al menos 50 ms en el tramo que
    recibe, aunque quede cortada en el borde, con tiempos relativos a ese tramo. Con contexto, el
    tramo `loop` se convierte en un bucle.

    Las muestras de la prueba son su propia posición, así el motor sabe qué parte del audio recibe.
    """

    def __init__(self, loop, trim=0.0):
        self.loop, self.trim = loop, trim
        self.model = SimpleNamespace(is_multilingual=True)
        self.hf_tokenizer = SimpleNamespace(
            encode=lambda text, add_special_tokens: SimpleNamespace(ids=text.split())
        )
        self.calls = []

    def transcribe(self, samples, **options):
        self.calls.append((len(samples), options))
        begin = float(samples[0]) / RATE
        finish = begin + len(samples) / RATE
        audible = [
            (n, text, max(0.0, start - begin), min(finish - begin, end - begin))
            for n, (text, start, end) in enumerate(REFERENCE)
            if min(end, finish) - max(start, begin) >= 0.05
        ]
        found = []
        for index in sorted({n // PER_SEGMENT for n, *_ in audible}):
            part = [item for item in audible if item[0] // PER_SEGMENT == index]
            first, last = part[0], part[-1]
            start, end = first[2], last[3]
            absolute = REFERENCE[first[0]][1], REFERENCE[last[0]][2]
            if options["condition_on_previous_text"] and self.loop[0] <= absolute[0] < self.loop[1]:
                end = max(start + 0.1, end - self.trim)
                found.append(segment(" bucle", start, end))
            else:
                words = [word(text, s, e) for _, text, s, e in part]
                found.append(segment("".join(w.word for w in words), start, end, words))
        return iter(found), SimpleNamespace(language=options["language"])


def transcribe_reference(loop, trim=0.0, **settings):
    engine = SpeechEngine(loop, trim)
    voice = Voice(engine, Settings("es", 2, style=False, continuity=True, opening=True, **settings))
    heard = []
    samples = np.arange(30 * RATE, dtype=np.float32)
    assert voice.choose_language(samples)
    voice.chunk(samples, 0, heard.append)
    return engine, [w.text for h in heard for w in h.words]


@pytest.mark.parametrize("trim", [0.0, 0.4], ids=["fin-exacto", "fin-en-medio-de-una-palabra"])
@pytest.mark.parametrize(
    "loop", [(0, 6), (10, 16), (24, 30)], ids=["bucle-al-inicio", "al-medio", "al-final"]
)
def test_a_redone_stretch_delivers_every_word_exactly_once(loop, trim):
    """El margen de medio segundo es contexto, no texto: ninguna palabra se repite ni se pierde."""
    engine, words = transcribe_reference(loop, trim)
    assert words == [text for text, _start, _end in REFERENCE]
    contexts = [options["condition_on_previous_text"] for _, options in engine.calls]
    assert False in contexts  # el tramo sí se volvió a transcribir sin contexto


def test_without_a_loop_continuity_delivers_the_reference_untouched():
    engine, words = transcribe_reference((100, 101))
    assert words == [text for text, _start, _end in REFERENCE] and len(engine.calls) == 1


def test_two_loops_in_one_stretch_are_both_redone_without_repeating_anything():
    class Twice(SpeechEngine):
        def transcribe(self, samples, **options):
            begin = float(samples[0]) / RATE
            self.loop = (4, 10) if begin < 9 else (18, 24)
            return super().transcribe(samples, **options)

    engine = Twice((4, 10))
    voice = Voice(engine, Settings("es", 2, style=False, continuity=True, opening=True))
    heard = []
    samples = np.arange(30 * RATE, dtype=np.float32)
    voice.choose_language(samples)
    voice.chunk(samples, 0, heard.append)
    assert [w.text for h in heard for w in h.words] == [text for text, _s, _e in REFERENCE]


def test_the_redo_always_moves_forward_so_it_cannot_spin():
    always_bad = [
        [segment("igual", 0.0, 0.2), segment("igual", 0.2, 0.4), segment("igual", 0.4, 0.6)]
    ] * 80
    engine = FakeEngine(always_bad)
    run(engine, Settings("es", 2, continuity=True), seconds=10)
    assert len(engine.calls) < 40


# --- nunca continuidad sin ejemplo (T13)


@pytest.mark.parametrize("language", ["ja", None], ids=["elegido", "detectado"])
def test_a_language_without_an_example_never_uses_continuity(language):
    engine = FakeEngine([[segment("Hola.", 0.0, 1.0)]], language="ja")
    voice, heard = run(
        engine, Settings(language, 2, hotwords="ACME", continuity=True, opening=True, style=True)
    )
    assert voice.language == "ja"
    options = [options for _, options in engine.calls]
    assert [o["condition_on_previous_text"] for o in options] == [False]  # como en «actual»
    assert options[0]["initial_prompt"] is None
    assert options[0]["hotwords"] == "ACME"  # las palabras propias siguen yendo
    assert [h.text for h in heard] == ["Hola."]


def test_continuity_needs_an_example_to_imitate_in_every_language():
    """Sin ejemplo en ninguna parte (ni al arrancar ni en las palabras) la continuidad sola es el
    peor caso: deja todo sin signos."""
    engine = FakeEngine([[segment("Hola.", 0.0, 1.0)]])
    run(engine, Settings("es", 2, style=False, opening=False, continuity=True))
    assert engine.calls[0][1]["condition_on_previous_text"] is False


def test_a_language_with_an_example_keeps_its_continuity():
    for settings in (
        Settings("es", 2, style=False, continuity=True, opening=True),
        Settings("en", 2, style=True, continuity=True),
    ):
        engine = FakeEngine([[segment("Hello.", 0.0, 1.0)]])
        run(engine, settings)
        assert engine.calls[0][1]["condition_on_previous_text"] is True


# --- puntuación sostenida en un video largo (T13)

SENTENCE = 8  # palabras por frase y por segmento
LONG_S = 12 * 60  # más de diez minutos
LONG = [(f"p{n}", n * 0.5 + 0.05, n * 0.5 + 0.45) for n in range(LONG_S * 2)]
FINAL_MARK = ".?!…"


class LosingEngine:
    """Habla de 12 minutos que el motor puntúa mientras recuerda el ejemplo.

    Al cruzar `lose_at` en una llamada con contexto lo pierde, como cuando faster-whisper lo borra
    por una temperatura alta, y el resto de esa llamada sale sin signos. `losing_calls` dice
    cuántas llamadas lo pierden (`None`: todas las que crucen ese punto). Con `never` el motor no
    puntúa nunca, ni con el ejemplo: un hablante, o un audio, que no lo permite.

    Las muestras de la prueba son su propia posición, así el motor sabe qué parte recibe. Entrega
    los segmentos de a uno, como el real, y anota hasta dónde llegaron a leerse.
    """

    def __init__(self, lose_at=None, losing_calls=1, never=False):
        self.lose_at, self.losing_calls, self.never = lose_at, losing_calls, never
        self.model = SimpleNamespace(is_multilingual=True)
        self.hf_tokenizer = SimpleNamespace(
            encode=lambda text, add_special_tokens: SimpleNamespace(ids=text.split())
        )
        self.calls, self.read_s, self.lost = [], 0.0, 0

    def transcribe(self, samples, **options):
        begin = float(samples[0]) / RATE
        finish = begin + len(samples) / RATE
        crosses = self.lose_at is not None and begin < self.lose_at < finish
        loses = options["condition_on_previous_text"] and crosses
        if loses and (self.losing_calls is None or self.lost < self.losing_calls):
            self.lost += 1
            styled_until = self.lose_at
        else:
            styled_until = float("inf") if options["condition_on_previous_text"] else begin + 30
        if options["initial_prompt"] is None or self.never:
            styled_until = -1.0
        self.calls.append((begin, finish - begin, options))
        return self._speak(begin, finish, styled_until), SimpleNamespace(language="es")

    def _speak(self, begin, finish, styled_until):
        for index in range(len(LONG) // SENTENCE):
            heard = [
                n
                for n in range(index * SENTENCE, (index + 1) * SENTENCE)
                if min(LONG[n][2], finish) - max(LONG[n][1], begin) >= 0.05
            ]
            if not heard:
                continue
            words = []
            for n in heard:
                text, start, end = LONG[n]
                mark = ""
                if start < styled_until:
                    mark = "." if n % SENTENCE == SENTENCE - 1 else "," if n % SENTENCE == 3 else ""
                words.append(
                    word(" " + text + mark, max(0.0, start - begin), min(finish, end) - begin)
                )
            self.read_s += words[-1].end - words[0].start
            yield segment("".join(w.word for w in words), words[0].start, words[-1].end, words)


def long_speech(engine, **settings):
    voice = Voice(engine, Settings("es", 2, style=False, continuity=True, opening=True, **settings))
    samples = np.arange(LONG_S * RATE, dtype=np.float32)
    heard = []
    assert voice.choose_language(samples)
    voice.chunk(samples, 0, heard.append)
    words = [w.text for h in heard for w in h.words]
    return heard, words


def bare(text):
    return text.replace(",", "").replace(".", "").strip()


def longest_dry_run(words):
    longest = current = 0
    for text in words:
        current = 0 if any(mark in text for mark in FINAL_MARK) else current + 1
        longest = max(longest, current)
    return longest


def test_the_punctuation_comes_back_after_the_engine_loses_its_context_mid_audio():
    engine = LosingEngine(lose_at=333.0)
    _, words = long_speech(engine)
    # exactamente las palabras de la referencia: ni repetidas ni perdidas
    assert [bare(w) for w in words] == [text for text, _s, _e in LONG]
    # y con signos en todo el audio: nunca más de una frase sin un punto
    assert longest_dry_run(words) <= SENTENCE
    assert sum("." in w for w in words) == len(LONG) // SENTENCE
    assert engine.lost == 1  # el motor sí perdió el contexto
    # llamada original, segunda versión del tramo seco y llamada nueva que sigue
    assert [(round(b), context["condition_on_previous_text"]) for b, _l, context in engine.calls][
        :1
    ] == [(0, True)]
    assert len(engine.calls) == 3
    assert all(options["initial_prompt"] == EXAMPLES["es"] for _b, _l, options in engine.calls)


def test_if_the_second_version_is_no_better_the_first_is_kept_and_nothing_repeats():
    engine = LosingEngine(lose_at=333.0, losing_calls=None)
    _, words = long_speech(engine)
    assert [bare(w) for w in words] == [text for text, _s, _e in LONG]
    assert len(engine.calls) == 3  # se reintenta una sola vez
    assert engine.lost == 2  # también la segunda versión perdió el contexto
    # el tramo seco queda como salió, pero el audio siguiente vuelve a puntuar con el ejemplo
    assert any("." in w for w in words[: 333 * 2 - 10])
    assert any("." in w for w in words[(333 + 120) * 2 :])
    assert longest_dry_run(words) < 2 * 100


def test_a_speaker_the_engine_never_punctuates_does_not_cause_endless_retries():
    engine = LosingEngine(never=True)
    _, words = long_speech(engine)
    assert [bare(w) for w in words] == [text for text, _s, _e in LONG]
    # cada reintento exige un tramo el doble de largo (60, 120, 240 s): son 3 y se lee 1,6 veces el
    # audio, no el doble
    assert len(engine.calls) == 7
    assert engine.read_s < 1.7 * LONG_S
    assert all(
        later[0] > before[0] for before, later in zip(engine.calls, engine.calls[2:], strict=False)
    )  # cada llamada nueva parte más adelante: nunca vuelve sobre lo ya hecho


def test_well_punctuated_speech_is_transcribed_in_one_pass():
    engine = LosingEngine()
    _, words = long_speech(engine)
    assert [bare(w) for w in words] == [text for text, _s, _e in LONG]
    assert len(engine.calls) == 1


class RetryEngine(LosingEngine):
    """La segunda versión del tramo seco (la segunda llamada) oye otra cosa: `hear` cambia cada
    palabra, y además corre sus tiempos."""

    def __init__(self, hear, **options):
        super().__init__(**options)
        self.hear = hear

    def transcribe(self, samples, **options):
        segments, info = super().transcribe(samples, **options)
        if len(self.calls) != 2:
            return segments, info
        return self._changed(segments), info

    def _changed(self, segments):
        position = 0
        for heard in segments:
            for item in heard.words:
                item.word = self.hear(position, item.word)
                item.start += 0.1
                item.end += 0.1
                position += 1
            heard.text = "".join(item.word for item in heard.words)
            yield heard


def assert_original_words_and_times(heard, words):
    assert [bare(w) for w in words] == [text for text, _s, _e in LONG]
    spoken = [w for h in heard for w in h.words]
    assert all(
        abs(w.start_ms - round(start * 1000)) <= 1 and abs(w.end_ms - round(end * 1000)) <= 1
        for w, (_t, start, end) in zip(spoken, LONG, strict=True)
    )


def test_a_retry_that_changes_words_only_brings_its_signs(caplog):
    def hear(position, text):
        return " no" + text[len(text.rstrip(".,")) :] if position % 9 == 4 else text

    engine = RetryEngine(hear, lose_at=333.0)
    heard, words = long_speech(engine)
    assert_original_words_and_times(heard, words)  # ni una palabra ni un tiempo del reintento
    assert longest_dry_run(words) <= 2 * SENTENCE  # y los signos vuelven donde coinciden
    assert len(engine.calls) == 3
    assert not caplog.records  # las diferencias no se registran


def test_a_retry_with_a_foreign_text_brings_nothing():
    engine = RetryEngine(lambda position, _text: f" x{position}.", lose_at=333.0)
    heard, words = long_speech(engine)
    assert_original_words_and_times(heard, words)
    assert not any(w.startswith(" x") for w in words)
    assert longest_dry_run(words) > 2 * SENTENCE  # el tramo seco queda como salió
    assert len(engine.calls) == 3  # y lo que sigue arranca de nuevo con el ejemplo


def test_retries_that_bring_nothing_are_spaced_out_like_useless_ones():
    class Foreign(LosingEngine):
        def transcribe(self, samples, **options):
            retry = len(self.calls) % 2 == 1
            segments, info = super().transcribe(samples, **options)
            if not retry:
                return segments, info
            foreign = segment("Otra cosa. Muy distinta.", 0.0, 1.0)
            return iter([foreign]), info

    engine = Foreign(never=True)
    _, words = long_speech(engine)
    assert [bare(w) for w in words] == [text for text, _s, _e in LONG]
    assert len(engine.calls) == 7  # 60, 120 y 240 s: no vuelve a empezar cada minuto


def test_a_language_without_an_example_is_not_watched_for_punctuation():
    engine = LosingEngine(never=True)
    voice = Voice(engine, Settings("ja", 2, continuity=True, opening=True))
    samples = np.arange(LONG_S * RATE, dtype=np.float32)
    heard = []
    assert voice.choose_language(samples)
    voice.chunk(samples, 0, heard.append)
    assert len(engine.calls) == 1 and len(heard) == len(LONG) // SENTENCE
