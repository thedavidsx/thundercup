from __future__ import annotations

from pathlib import Path

from videoscriptio.application.ports.jobs import Cancellation
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.media import Media
from videoscriptio.infrastructure.media.arguments import restricted_input
from videoscriptio.infrastructure.media.binaries import MediaBinaries
from videoscriptio.infrastructure.media.limits import MediaLimits
from videoscriptio.infrastructure.media.process import ProcessRunner
from videoscriptio.infrastructure.security.source_validator import reading_source


class FFmpegAudioExtractor:
    def __init__(self, binaries: MediaBinaries, runner: ProcessRunner, limits: MediaLimits) -> None:
        self._binaries = binaries
        self._runner = runner
        self._limits = limits

    def extract(self, media: Media, destination: str, cancellation: Cancellation) -> None:
        # first_pts=0 rellena con silencio si el audio parte después que la imagen, y async
        # rellena los huecos: así un segundo del WAV es un segundo de reproducción.
        command = [
            str(self._binaries.ffmpeg), "-hide_banner", "-nostdin", "-v", "error",
            *restricted_input(media.source),
            "-map", "0:a:0", "-vn", "-sn", "-dn",
            "-af", "aresample=16000:async=1:first_pts=0", "-ac", "1",
            "-c:a", "pcm_s16le", "-f", "wav", "-y", f"file:{destination}",
        ]  # fmt: skip
        with reading_source(media):
            try:
                self._runner.run(
                    command,
                    timeout_s=self._limits.audio_timeout_s,
                    max_output=1024,
                    cancellation=cancellation,
                )
            except VideoScriptioError as error:
                if error.code is ErrorCode.ENGINE_FAILED:
                    raise VideoScriptioError(ErrorCode.AUDIO_UNREADABLE) from error
                raise
            if not Path(destination).is_file():
                raise VideoScriptioError(ErrorCode.AUDIO_UNREADABLE)
