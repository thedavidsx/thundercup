"""El video elegido por el usuario."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Media:
    """Metadatos comprobados de un video.

    `source` es la ruta privada: queda fuera de `repr` para que no llegue a un registro.
    `width` y `height` son el tamaño visible, con rotación y píxel cuadrado aplicados.
    `origin_ms` es la marca del contenedor que corresponde al instante 0 de reproducción.
    `size` y `modified_ns` son el tamaño y la fecha del archivo al importarlo: con ellos se
    reconoce que sigue siendo el mismo.
    """

    id: str
    name: str
    source: str = field(repr=False)
    duration_ms: int
    width: int
    height: int
    rotation: int
    has_audio: bool
    origin_ms: int = 0
    video_codec: str = ""
    audio_codec: str | None = None
    size: int = field(default=0, repr=False)
    modified_ns: int = field(default=0, repr=False)

    def clamp(self, instant_ms: int) -> int:
        """Lleva un instante al rango [0, duración)."""
        return min(max(0, instant_ms), max(0, self.duration_ms - 1))
