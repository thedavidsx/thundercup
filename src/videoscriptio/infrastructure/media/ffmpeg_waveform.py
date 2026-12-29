from __future__ import annotations

import numpy as np

from videoscriptio.application.ports.jobs import Cancellation
from videoscriptio.domain.media import Media
from videoscriptio.infrastructure.media.arguments import restricted_input
from videoscriptio.infrastructure.media.binaries import MediaBinaries
from videoscriptio.infrastructure.media.limits import MediaLimits
from videoscriptio.infrastructure.media.process import ProcessRunner
from videoscriptio.infrastructure.security.source_validator import reading_source

_RATE = 8000


class FFmpegWaveformReader:
    """Nivel del audio real por tramos. Lee en bloques: no guarda el audio en memoria."""

    def __init__(self, binaries: MediaBinaries, runner: ProcessRunner, limits: MediaLimits) -> None:
        self._binaries = binaries
        self._runner = runner
        self._limits = limits

    def peaks(self, media: Media, bars: int, cancellation: Cancellation) -> tuple[float, ...]:
        command = [
            str(self._binaries.ffmpeg), "-hide_banner", "-nostdin", "-v", "error",
            *restricted_input(media.source), "-map", "0:a:0", "-vn", "-sn", "-dn",
            "-af", f"aresample={_RATE}:async=1:first_pts=0", "-ac", "1",
            "-f", "s16le", "pipe:1",
        ]  # fmt: skip
        energy = np.zeros(bars, np.float64)
        counts = np.zeros(bars, np.int64)
        total = max(1, media.duration_ms * _RATE // 1000)
        position = 0

        def consume(chunk: bytes) -> None:
            nonlocal position
            samples = np.frombuffer(chunk[: len(chunk) // 2 * 2], np.int16).astype(np.float64)
            slots = np.minimum((position + np.arange(len(samples))) * bars // total, bars - 1)
            np.add.at(energy, slots, samples**2)
            np.add.at(counts, slots, 1)
            position += len(samples)

        with reading_source(media):
            self._runner.stream(
                command, consume, timeout_s=self._limits.audio_timeout_s, cancellation=cancellation
            )
        return tuple(float(value) for value in np.sqrt(energy / np.maximum(counts, 1)))
