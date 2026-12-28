"""Puntuación sostenida: reconocer un tramo largo de habla sin ningún signo final.

Con el texto anterior como contexto el motor copia el estilo de lo que ya escribió. Si por dentro
descarta ese contexto (faster-whisper lo hace al caer en una temperatura alta), el ejemplo de
estilo ya no está y el texto puede seguir sin puntos hasta el próximo corte. Aquí solo se decide
cuándo un tramo se ve así y si su segunda versión es mejor; volver a transcribir es del motor.
"""

from __future__ import annotations

from collections.abc import Sequence

from videoscriptio.domain.hallucination import Heard

FINAL_MARKS = ".?!…"
_OTHER_MARKS = ",;:"
DRY_MS = 60_000  # un minuto de habla sin un solo signo final ya no es una pausa de estilo
DRY_WORDS = 100  # y con palabras suficientes: un minuto de música con tres palabras no cuenta
GROWTH = 2  # tras un reintento inútil, el siguiente tramo debe ser el doble de largo
SIZE_RANGE = (0.8, 1.25)  # la segunda versión no puede perder ni inventar palabras


def has_final_mark(text: str) -> bool:
    return any(char in FINAL_MARKS for char in text)


def word_count(items: Sequence[Heard]) -> int:
    return sum(len(item.text.split()) for item in items)


def score(items: Sequence[Heard]) -> tuple[int, int]:
    """(signos finales, otros signos): los finales mandan."""
    text = "".join(item.text for item in items)
    return (
        sum(char in FINAL_MARKS for char in text),
        sum(char in _OTHER_MARKS for char in text),
    )


def is_better(old: Sequence[Heard], new: Sequence[Heard]) -> bool:
    """Si `new` puntúa mejor que `old` sin perder ni inventar palabras."""
    before = word_count(old)
    if before == 0:
        return False
    low, high = SIZE_RANGE
    return low <= word_count(new) / before <= high and score(new) > score(old)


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
