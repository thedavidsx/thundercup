"""Texto para pegarle a una IA: párrafos de frases completas, con el tiempo al comienzo.

Solo texto. Sin imágenes, sin formato y sin marcas que no sean el tiempo. Usa el texto que ve la
persona en Revisar, con sus correcciones, y no cambia, agrega ni quita palabras: solo decide dónde
empieza cada párrafo.
"""

from __future__ import annotations

from collections.abc import Sequence

from videoscriptio.domain.phrases import ends_sentence
from videoscriptio.domain.segments import Segment, clean_text
from videoscriptio.domain.timeline import format_clock

PARAGRAPH_GAP_MS = 3_000  # una pausa así abre otro párrafo
PARAGRAPH_CHARS = 500  # pasado esto, el párrafo termina donde termine la frase
_LONG_FROM_MS = 3_600_000


def build_ai_text(segments: Sequence[Segment], duration_ms: int = 0) -> str:
    """`[mm:ss] párrafo`, separados por una línea en blanco. Vacío si no hay texto."""
    kept = sorted(
        ((segment, clean_text(segment.text)) for segment in segments),
        key=lambda pair: pair[0].start_ms,
    )
    kept = [(segment, text) for segment, text in kept if text]
    if not kept:
        return ""
    long_clock = max(duration_ms, kept[-1][0].end_ms) >= _LONG_FROM_MS
    paragraphs: list[tuple[int, list[str]]] = []
    previous: Segment | None = None
    for segment, text in kept:
        if previous is None or _opens_paragraph(previous, segment, paragraphs[-1][1]):
            paragraphs.append((segment.start_ms, []))
        paragraphs[-1][1].append(text)
        previous = segment
    return "\n\n".join(
        f"[{format_clock(start, long=long_clock)}] {' '.join(texts)}" for start, texts in paragraphs
    )


def _opens_paragraph(previous: Segment, current: Segment, texts: list[str]) -> bool:
    if current.start_ms - previous.end_ms >= PARAGRAPH_GAP_MS:
        return True
    return sum(len(text) for text in texts) >= PARAGRAPH_CHARS and ends_sentence(texts[-1])
