from __future__ import annotations

from videoscriptio.application.ports.jobs import Cancellation
from videoscriptio.application.ports.media import WaveformReader
from videoscriptio.domain.media import Media

BARS = 134


class ReadWaveform:
    def __init__(self, reader: WaveformReader) -> None:
        self._reader = reader

    def execute(self, media: Media, cancellation: Cancellation) -> tuple[float, ...]:
        """Alturas entre 0 y 1. Vacío si no hay audio: la vista usa una barra de tiempo."""
        if not media.has_audio:
            return ()
        peaks = self._reader.peaks(media, BARS, cancellation)
        top = max(peaks, default=0.0)
        return tuple(peak / top for peak in peaks) if top > 0 else tuple(0.0 for _ in peaks)
