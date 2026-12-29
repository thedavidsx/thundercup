from __future__ import annotations

from collections.abc import Callable

import numpy as np

from videoscriptio.application.ports.jobs import Cancellation
from videoscriptio.domain.media import Media
from videoscriptio.infrastructure.image_processing.changes import (
    ChangeTracker,
    Thresholds,
    reduced_size,
)
from videoscriptio.infrastructure.media.arguments import restricted_input
from videoscriptio.infrastructure.media.binaries import MediaBinaries
from videoscriptio.infrastructure.media.limits import MediaLimits
from videoscriptio.infrastructure.media.process import ProcessRunner
from videoscriptio.infrastructure.security.source_validator import reading_source


class FFmpegChangeDetector:
    """FFmpeg decodifica y reduce; aquí llegan solo cuadros chicos en gris, de a uno."""

    def __init__(
        self,
        binaries: MediaBinaries,
        runner: ProcessRunner,
        limits: MediaLimits,
        thresholds: Thresholds,
    ) -> None:
        self._binaries = binaries
        self._runner = runner
        self._limits = limits
        self._thresholds = thresholds

    def detect(
        self, media: Media, cancellation: Cancellation, on_progress: Callable[[float], None]
    ) -> list[int]:
        rate = self._thresholds.samples_per_second
        width, height = reduced_size(media.width, media.height, self._thresholds.long_side)
        # round=up: una muestra nunca muestra algo que todavía no se veía en ese instante.
        filters = f"fps={rate}:start_time=0:round=up,scale={width}:{height}:flags=area,format=gray"
        command = [
            str(self._binaries.ffmpeg), "-hide_banner", "-nostdin", "-v", "error",
            *restricted_input(media.source),
            "-map", "0:V:0", "-an", "-sn", "-dn", "-vf", filters, "-f", "rawvideo", "pipe:1",
        ]  # fmt: skip
        tracker = ChangeTracker(self._thresholds)
        size = width * height
        count = 0

        def consume(chunk: bytes) -> None:
            nonlocal count
            if len(chunk) < size:
                return
            time_ms = count * 1000 // rate
            tracker.push(time_ms, np.frombuffer(chunk, np.uint8).reshape(height, width))
            count += 1
            on_progress(min(1.0, time_ms / media.duration_ms))

        with reading_source(media):
            self._runner.stream(
                command,
                consume,
                timeout_s=self._limits.detection_timeout_s,
                cancellation=cancellation,
                chunk_size=size,
            )
        return [instant for instant in tracker.instants if instant < media.duration_ms]
