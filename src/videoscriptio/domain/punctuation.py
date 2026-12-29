"""Puntuación sostenida: reconocer un tramo largo sin frases cerradas y sumarle signos.

Con el texto anterior como contexto el motor copia el estilo de lo que ya escribió. Si por dentro
descarta ese contexto (faster-whisper lo hace al caer en una temperatura alta), el ejemplo de
estilo ya no está y el texto puede seguir sin puntos hasta el próximo corte. Aquí solo se decide
cuándo un tramo se ve así y qué se toma de su segunda versión; volver a transcribir es del motor.

La segunda versión aporta signos y mayúsculas, nunca palabras: lo dicho y sus tiempos son siempre
los de la primera.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from difflib import SequenceMatcher

from videoscriptio.domain.hallucination import Heard
from videoscriptio.domain.phrases import RawWord, ends_sentence

DRY_MS = 60_000  # un minuto de habla sin un solo signo final ya no es una pausa de estilo
DRY_WORDS = 100  # y con palabras suficientes: un minuto de música con tres palabras no cuenta
GROWTH = 2  # tras un reintento inútil, el siguiente tramo debe ser el doble de largo

_OTHER_MARKS = ",;:"
_OPENING = "¿¡"
_MARKS = ".,;:?!…。！？，；："
_WRAPPERS = "\"'“”‘’«»()[]{}"
_TOKEN = re.compile(r"\S+")
# Los puntos suspensivos abren; un punto solo no: «.11» y «.NET» son parte de la palabra.
_LEAD = re.compile(rf"(?:[{re.escape(_OPENING + _WRAPPERS)}…]|\.\.\.)*")


def has_final_mark(text: str) -> bool:
    """Si alguna palabra cierra una frase, con el mismo criterio con que se agrupan las frases."""
    return any(ends_sentence(word) for word in text.split())


def word_count(items: Sequence[Heard]) -> int:
    return sum(len(item.text.split()) for item in items)


def score(items: Sequence[Heard]) -> tuple[int, int]:
    """(palabras que cierran frase, otros signos): los finales mandan."""
    return (
        sum(ends_sentence(word) for item in items for word in item.text.split()),
        sum(char in _OTHER_MARKS for item in items for char in item.text),
    )


@dataclass(frozen=True, slots=True)
class Difference:
    """Un punto donde las dos versiones no dicen lo mismo. Se conserva `original`."""

    start_ms: int
    end_ms: int
    original: str
    retry: str


@dataclass(frozen=True, slots=True)
class Fusion:
    heard: tuple[Heard, ...]
    differences: tuple[Difference, ...] = ()


@dataclass(frozen=True, slots=True)
class _Token:
    """Una palabra escrita (sin espacios) y dónde está dentro de su segmento."""

    item: int
    begin: int  # posiciones en el texto unido de las palabras del motor
    end: int
    text: str
    word: str  # sin los signos ni las comillas de los bordes
    start_ms: int
    end_ms: int


def _words_of(heard: Heard) -> tuple[RawWord, ...]:
    return heard.words or (RawWord(heard.start_ms, heard.end_ms, heard.text),)


def _split(token: str) -> tuple[str, str, str]:
    """(apertura, palabra, cierre)."""
    lead = _LEAD.match(token)
    head = lead.group() if lead else ""
    word = token[len(head) :].rstrip(_MARKS + _WRAPPERS)
    return head, word, token[len(head) + len(word) :]


def _tokens(items: Sequence[Heard]) -> list[_Token]:
    """Las palabras dichas, en orden. Un signo suelto no es una palabra."""
    found: list[_Token] = []
    for index, heard in enumerate(items):
        words = _words_of(heard)
        owners = [word for word in words for _ in word.text]
        for match in _TOKEN.finditer("".join(word.text for word in words)):
            _lead, core, _trail = _split(match.group())
            if core:
                begin, end = match.span()
                found.append(
                    _Token(
                        index,
                        begin,
                        end,
                        match.group(),
                        core,
                        owners[begin].start_ms,
                        owners[end - 1].end_ms,
                    )
                )
    return found


def _capitals(word: str) -> int:
    return sum(char.isupper() for char in word)


def _marks(text: str, marks: str = _MARKS) -> str:
    return "".join(char for char in text if char in marks)


def _take_signs(chars: list[str], token: _Token, other: str) -> None:
    """Pasa a `token` los signos y mayúsculas de `other`, que dice la misma palabra.

    La palabra nunca queda sin el signo que tenía: uno distinto de la segunda versión lo reemplaza,
    salvo que así un fin de frase bajara a coma. Las comillas y paréntesis son los de la primera.
    `chars` trae una posición por carácter original, así cada signo queda en la palabra del motor
    que corresponde.
    """
    lead, word, trail = _split(token.text)
    other_lead, other_word, other_trail = _split(other)
    start = token.begin + len(lead)
    if _capitals(other_word) > _capitals(word) and len(other_word) == len(word):
        chars[start : start + len(word)] = other_word
    opening = _marks(other_lead, _OPENING)
    if opening and not _marks(lead, _OPENING):
        chars[start] = opening + chars[start]
    added = _marks(other_trail)
    if not added or added == _marks(trail):
        return
    wrappers = "".join(char for char in trail if char not in _MARKS)
    if ends_sentence(token.text) and not ends_sentence(word + wrappers + added):
        return
    for position in range(start + len(word), token.end):
        if chars[position] in _MARKS:
            chars[position] = ""
    chars[token.end - 1] += added


def _rebuild(heard: Heard, chars: list[str]) -> Heard:
    words: list[RawWord] = []
    position = 0
    for word in _words_of(heard):
        end = position + len(word.text)
        words.append(replace(word, text="".join(chars[position:end])))
        position = end
    text = "".join(word.text for word in words)
    if text == "".join(word.text for word in _words_of(heard)):
        return heard
    return replace(heard, text=text, words=tuple(words) if heard.words else ())


def _difference(
    tokens: Sequence[_Token], first: int, last: int, retry: Sequence[_Token]
) -> Difference:
    """`tokens[first:last]` frente a lo que dijo el reintento en su lugar."""
    if first < last:
        start_ms, end_ms = tokens[first].start_ms, tokens[last - 1].end_ms
    else:  # el reintento oyó algo de más: queda en el instante donde habría ido
        start_ms = end_ms = tokens[first - 1].end_ms if first else tokens[0].start_ms
    return Difference(
        start_ms,
        end_ms,
        " ".join(token.text for token in tokens[first:last]),
        " ".join(token.text for token in retry),
    )


def merge_punctuation(original: Sequence[Heard], retry: Sequence[Heard]) -> Fusion:
    """Las palabras de `original`, en orden y con sus tiempos, con los signos que `retry` aporta.

    Las dos versiones se alinean palabra por palabra, sin importar mayúsculas ni signos. Solo una
    palabra igual recibe algo. Si coincide menos de la mitad de las palabras de la versión más
    larga, `retry` es otro texto y no aporta nada.
    """
    old, new = _tokens(original), _tokens(retry)
    if not old:
        return Fusion(tuple(original))
    matcher = SequenceMatcher(
        None, [t.word.lower() for t in old], [t.word.lower() for t in new], autojunk=False
    )
    opcodes = matcher.get_opcodes()
    differences = tuple(
        _difference(old, i1, i2, new[j1:j2]) for tag, i1, i2, j1, j2 in opcodes if tag != "equal"
    )
    matched = sum(i2 - i1 for tag, i1, i2, _j1, _j2 in opcodes if tag == "equal")
    if matched * 2 < max(len(old), len(new)):
        return Fusion(tuple(original), differences)
    chars = [list("".join(word.text for word in _words_of(heard))) for heard in original]
    for tag, i1, i2, j1, _j2 in opcodes:
        if tag == "equal":
            for token, other in zip(old[i1:i2], new[j1 : j1 + i2 - i1], strict=True):
                _take_signs(chars[token.item], token, other.text)
    return Fusion(
        tuple(_rebuild(heard, edited) for heard, edited in zip(original, chars, strict=True)),
        differences,
    )


class DryRun:
    """Retiene lo dicho desde la última frase cerrada y avisa cuando ya es demasiado largo.

    Una frase cerrada suelta todo lo retenido: en habla bien puntuada nunca se acumula más que un
    segmento. Si un reintento no mejora nada, el próximo aviso exige el doble de tramo, así un
    hablante que de verdad no hace pausas provoca reintentos cada vez más espaciados, no uno por
    minuto. Una frase cerrada o un reintento que mejora vuelven al largo inicial.
    """

    def __init__(self, limit_ms: int = DRY_MS, min_words: int = DRY_WORDS) -> None:
        self._base = limit_ms
        self._limit = limit_ms
        self._min_words = min_words
        self._held: list[Heard] = []

    def push(self, heard: Heard) -> tuple[Heard, ...]:
        """Retiene `heard`. Si cierra una frase, entrega todo lo retenido."""
        self._held.append(heard)
        if not has_final_mark(heard.text):
            return ()
        self._limit = self._base
        return self.take()

    @property
    def dry(self) -> bool:
        if not self._held:
            return False
        span = self._held[-1].end_ms - self._held[0].start_ms
        return span >= self._limit and word_count(self._held) >= self._min_words

    def take(self) -> tuple[Heard, ...]:
        held, self._held = tuple(self._held), []
        return held

    def retried(self, improved: bool) -> None:
        self._limit = self._base if improved else self._limit * GROWTH
