"""S02: opciones de entrada comunes a FFmpeg y ffprobe."""

from __future__ import annotations


def restricted_input(path: str) -> list[str]:
    """Solo archivos locales y solo los demuxers de los contenedores admitidos.

    Con esto una lista HLS, DASH o concat renombrada a .mp4 no se abre, ni por lo tanto
    puede pedir otras rutas o direcciones.
    """
    return [
        "-protocol_whitelist", "file",
        "-format_whitelist", "mov,matroska,webm",
        "-i", f"file:{path}",
    ]  # fmt: skip
