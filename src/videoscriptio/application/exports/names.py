"""Nombres de carpeta y archivo seguros en Windows y en Linux."""

from __future__ import annotations

import re
import unicodedata

from videoscriptio.domain.segments import clean_text

_FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
_RESERVED = re.compile(r"^(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])$", re.IGNORECASE)
_MAX_LENGTH = 80
DEFAULT_NAME = "exportacion"


def is_safe_part(part: str) -> bool:
    """Un componente de ruta que Windows y Linux aceptan tal cual, sin sorpresas."""
    return (
        bool(part)
        and part not in (".", "..")
        and not _FORBIDDEN.search(part)
        and clean_text(part) == part  # sin marcas invisibles ni espacios raros
        and part == part.rstrip(" .")
        and not _RESERVED.match(part.split(".")[0].rstrip(" "))
    )


def safe_name(text: str) -> str:
    """Un nombre simple: conserva tildes y ñ, y evita lo que Windows no admite.

    Cambia los caracteres prohibidos por «_», quita puntos y espacios del final y marca los
    nombres reservados (`CON`, `NUL`, `COM1`…), que en Windows lo son también con extensión.
    """
    name = _FORBIDDEN.sub("_", unicodedata.normalize("NFC", clean_text(text)))
    name = name[:_MAX_LENGTH].strip(" .")
    if not name.strip("_ ."):
        return DEFAULT_NAME
    head, dot, rest = name.partition(".")
    if _RESERVED.match(head.rstrip(" ")):
        name = f"{head.rstrip(' ')}_{dot}{rest}"  # `aux.final` también es reservado
    return name
