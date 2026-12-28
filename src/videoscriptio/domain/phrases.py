"""Frases completas a partir de las palabras con tiempos que entrega el motor.

El motor corta donde le conviene a su ventana de 30 s, no donde termina una idea. Aquí se vuelven
a juntar las palabras: se corta en puntuación final o en una pausa clara, y solo si una frase
se alarga demasiado se busca el mejor punto dentro de ella. Nunca se cambia, agrega ni quita una
palabra: unir el texto de las frases da exactamente el texto de las palabras.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from videoscriptio.domain.segments import RawSegment

PAUSE_MS = 1_200  # una pausa así corta aunque no haya punto
SOFT_PAUSE_MS = 400  # una pausa menor sirve para cortar una frase que ya es demasiado larga
MAX_CHARS = 220
MAX_MS = 18_000

_FINAL = re.compile(r"(?:[?!…。！？]|(?<!\.)\.)[\"'”’»)\]]*$")
_BREAK_PUNCTUATION = re.compile(r"[,;:，；：][\"'”’»)\]]*$")
# «Sr.» o «Dra.» no terminan una frase. Un punto de más aquí parte «Dra. Pérez» en dos.
_ABBREVIATIONS = frozenset(
    {"sr", "sra", "srta", "dr", "dra", "prof", "ing", "lic", "mr", "mrs", "ms", "vs"}
    | {"sres", "drs", "profa", "arq", "av", "pág", "págs", "núm", "ej"}
)
_LAST_WORD = re.compile(r"([^\W\d_]+)\.[\"'”’»)\]]*$")


@dataclass(frozen=True, slots=True)
class RawWord:
    """Una palabra tal como la entrega el motor, con su espacio inicial si lo tiene."""

    start_ms: int
    end_ms: int
    text: str


def ends_sentence(text: str) -> bool:
    stripped = text.strip()
    if not _FINAL.search(stripped):
        return False
    found = _LAST_WORD.search(stripped)
    return not (found and found.group(1).casefold() in _ABBREVIATIONS)


def group_phrases(words: Iterable[RawWord]) -> tuple[RawSegment, ...]:
    """Una frase por cada grupo de palabras. `"".join` de los textos no cambia."""
    ordered = sorted((word for word in words if word.text.strip()), key=lambda w: w.start_ms)
    phrases: list[RawSegment] = []
    current: list[RawWord] = []

    def close(group: list[RawWord]) -> None:
        if group:
            start = group[0].start_ms
            end = max(group[-1].end_ms, start + 1)
            phrases.append(RawSegment(start, end, "".join(word.text for word in group)))

    for word in ordered:
        if current and word.start_ms - current[-1].end_ms >= PAUSE_MS:
            close(current)
            current = []
        current.append(word)
        if ends_sentence(word.text):
            close(current)
            current = []
        elif _too_long(current):
            cut = _best_cut(current)
            close(current[:cut])
            current = current[cut:]
    close(current)
    return tuple(phrases)


def _too_long(words: list[RawWord]) -> bool:
    chars = sum(len(word.text) for word in words)
    return chars > MAX_CHARS or words[-1].end_ms - words[0].start_ms > MAX_MS


def _best_cut(words: list[RawWord]) -> int:
    """Cuántas palabras quedan a la izquierda. Se prefiere una coma o una pausa a un corte seco."""
    last = len(words) - 1  # la palabra que acaba de entrar no se separa de su frase
    candidates = [
        index
        for index in range(1, last)
        if _BREAK_PUNCTUATION.search(words[index - 1].text.strip())
        or words[index].start_ms - words[index - 1].end_ms >= SOFT_PAUSE_MS
    ]
    if candidates:
        return candidates[-1]
    gaps = [(words[index].start_ms - words[index - 1].end_ms, index) for index in range(1, last)]
    best = max(gaps, default=(0, 0))
    return best[1] if best[0] > 0 else max(1, last)
