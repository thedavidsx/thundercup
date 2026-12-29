"""Extracción de fotogramas con su marca de tiempo real.

No se supone una frecuencia constante. Primero se leen las marcas de presentación del
archivo (solo los paquetes, sin decodificar), se elige el fotograma visible en el instante
pedido y se extrae exactamente ese. FFmpeg informa la marca del cuadro que entregó y es esa
la que se devuelve.
"""

from __future__ import annotations

import re
from array import array
from bisect import bisect_right

from videoscriptio.application.ports.jobs import Cancellation
from videoscriptio.application.ports.media import Frame
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.media import Media
from videoscriptio.infrastructure.media.arguments import restricted_input
from videoscriptio.infrastructure.media.binaries import MediaBinaries
from videoscriptio.infrastructure.media.limits import MediaLimits
from videoscriptio.infrastructure.media.process import ProcessRunner
from videoscriptio.infrastructure.security.source_validator import (
    ensure_unchanged,
    reading_source,
)

_PTS = re.compile(r"Parsed_showinfo.*?\bpts_time:\s*(-?[\d.]+)")
_PNG_SIZE = slice(16, 24)
# Margen al buscar un cuadro: menos de medio cuadro a 240 fps.
_SEEK_MARGIN_US = 1500


def parse_timeline(csv: bytes, origin_us: int) -> array[int]:
    """Marcas en µs desde el inicio de reproducción, ordenadas y sin paquetes descartados."""
    marks: list[int] = []
    for line in csv.decode("ascii", "replace").splitlines():
        parts = line.strip().split(",")
        # «D»: paquete que una lista de edición deja fuera de la presentación.
        if len(parts) > 1 and "D" in parts[1]:
            continue
        try:
            marks.append(round(float(parts[0]) * 1_000_000) - origin_us)
        except ValueError:
            continue
    return array("q", sorted(set(marks)))


class FFmpegFrameReader:
    def __init__(self, binaries: MediaBinaries, runner: ProcessRunner, limits: MediaLimits) -> None:
        self._binaries = binaries
        self._runner = runner
        self._limits = limits
        self._indexed: tuple[str, array[int]] | None = None

    def read(self, media: Media, at_ms: int, cancellation: Cancellation | None = None) -> Frame:
        with reading_source(media):
            return self._extract(media, at_ms, cancellation)

    def _extract(self, media: Media, at_ms: int, cancellation: Cancellation | None) -> Frame:
        timeline = self._timeline(media, cancellation)
        # Un milisegundo entero puede quedar justo antes de la marca (33 ms ante 33,333 ms).
        position = bisect_right(timeline, at_ms * 1000 + 999) - 1
        target_us = timeline[max(0, position)]
        command = [
                str(self._binaries.ffmpeg),
                "-hide_banner",
                "-nostdin",
                "-nostats",
                "-loglevel",
                "info",
                "-copyts",
                "-ss",
                f"{max(0, target_us - _SEEK_MARGIN_US) / 1_000_000:.6f}",
                *restricted_input(media.source),
                "-map",
                "0:V:0",
                "-an",
                "-sn",
                "-dn",
                "-vf",
                "scale=iw*sar:ih,setsar=1,showinfo=checksum=0",
                "-frames:v",
                "1",
                "-c:v",
                "png",
                "-f",
                "image2pipe",
                "pipe:1",
            ]  # fmt: skip
        output = self._runner.run(
            command,
            timeout_s=self._limits.frame_timeout_s,
            max_output=media.width * media.height * 8 + 1024 * 1024,
            cancellation=cancellation,
        )
        mark = _PTS.search(output.stderr)
        if mark is None or not output.stdout.startswith(b"\x89PNG"):
            raise VideoScriptioError(ErrorCode.FRAME_UNAVAILABLE)
        size = output.stdout[_PNG_SIZE]
        time_us = round(float(mark.group(1)) * 1_000_000) - media.origin_ms * 1000
        return Frame(
            time_ms=max(0, time_us // 1000),
            width=int.from_bytes(size[:4], "big"),
            height=int.from_bytes(size[4:], "big"),
            png=output.stdout,
        )

    def _timeline(self, media: Media, cancellation: Cancellation | None) -> array[int]:
        if self._indexed and self._indexed[0] == media.id:
            return self._indexed[1]
        command = [
                str(self._binaries.ffprobe),
                "-v",
                "error",
                "-select_streams",
                "V:0",
                "-show_entries",
                "packet=pts_time,flags",
                "-of",
                "csv=p=0",
                *restricted_input(media.source),
            ]  # fmt: skip
        output = self._runner.run(
            command,
            timeout_s=self._limits.index_timeout_s,
            max_output=self._limits.max_index_bytes,
            cancellation=cancellation,
        )
        timeline = parse_timeline(output.stdout, media.origin_ms * 1000)
        if not timeline:
            raise VideoScriptioError(ErrorCode.FRAME_UNAVAILABLE)
        ensure_unchanged(media)  # un índice leído de otro archivo no se guarda
        self._indexed = (media.id, timeline)
        return timeline
