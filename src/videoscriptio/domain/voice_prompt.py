"""Lo que se le muestra al motor antes de transcribir: un ejemplo de estilo y palabras propias.

Whisper imita el estilo del texto que recibe como contexto. Sin ejemplo, cada ventana de 30 s se
transcribe «en frío» y sale casi sin comas. Con un párrafo bien puntuado en el idioma del audio,
la puntuación se parece a la del ejemplo. El ejemplo nunca es parte de lo dicho: `echoes_example`
lo reconoce para descartarlo si el motor lo repite, por ejemplo sobre un silencio.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable

from videoscriptio.domain.segments import clean_text

MAX_NAMES_CHARS = 200
ECHO_WORDS = 6  # tantas palabras seguidas del ejemplo en una salida la delatan

# Frases con comas, dos puntos, punto y coma y pregunta, y poco probables como frase real.
EXAMPLES: dict[str, str] = {
    "es": (
        "Disculpen la demora: ya cargué la carpeta azul, aunque falta una firma, "
        "la del contador. ¿Alguien sabe si la tiene Marcela, o hay que pedirla de nuevo?"
    ),
    "en": (
        "Sorry about the delay: I already uploaded the blue folder, although one signature "
        "is missing, the accountant's. Does anyone know if Marcela has it, or do we ask again?"
    ),
    "pt": (
        "Desculpem a demora: já carreguei a pasta azul, embora falte uma assinatura, "
        "a do contador. Alguém sabe se a Marcela a tem, ou temos de pedi-la de novo?"
    ),
}

_WORD = re.compile(r"\w+", re.UNICODE)


def clean_names(raw: str) -> str:
    """Nombres y siglas del video como una línea corta. Es texto de la persona: sin confianza."""
    return clean_text(raw)[:MAX_NAMES_CHARS].strip()


def example_for(language: str | None) -> str:
    """El ejemplo del idioma, o nada si no hay uno: otro idioma no se puede imitar con este."""
    return EXAMPLES.get(language or "", "")


def fit_prompt(example: str, names: str, count_tokens: Callable[[str], int], limit: int) -> str:
    """Ejemplo y palabras propias en un solo texto de a lo más `limit` fichas.

    El ejemplo va completo y al final, que es lo que más pesa en el estilo. Las palabras propias
    ocupan lo que sobra y se recortan por palabras enteras: ninguno desplaza al otro.
    """
    room = limit - count_tokens(example) - 1
    kept: list[str] = []
    for word in names.split():
        if room <= 0 or count_tokens(" ".join([*kept, word])) > room:
            break
        kept.append(word)
    return " ".join([*kept, example]).strip()


def _words(text: str) -> list[str]:
    folded = unicodedata.normalize("NFD", text.casefold())
    stripped = "".join(char for char in folded if not unicodedata.combining(char))
    return _WORD.findall(stripped)


def echoes_example(text: str, example: str) -> bool:
    """Si `text` repite al menos `ECHO_WORDS` palabras seguidas del ejemplo, sin importar tildes
    ni signos."""
    spoken, model = _words(text), _words(example)
    if len(spoken) < ECHO_WORDS or len(model) < ECHO_WORDS:
        return False
    grams = {tuple(model[i : i + ECHO_WORDS]) for i in range(len(model) - ECHO_WORDS + 1)}
    return any(
        tuple(spoken[i : i + ECHO_WORDS]) in grams for i in range(len(spoken) - ECHO_WORDS + 1)
    )
