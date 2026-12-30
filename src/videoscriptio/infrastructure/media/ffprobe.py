"""Sondeo con ffprobe y línea de tiempo de presentación."""

from __future__ import annotations

import json
import math
import uuid
from collections.abc import Mapping, Sequence
from typing import Any

from videoscriptio.application.ports.media import ValidatedSource
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.media import Media
from videoscriptio.infrastructure.media.arguments import restricted_input
from videoscriptio.infrastructure.media.binaries import MediaBinaries
from videoscriptio.infrastructure.media.limits import MediaLimits
from videoscriptio.infrastructure.media.process import ProcessRunner

_FIELDS = (
    "format=duration,start_time"
    ":stream=codec_type,codec_name,width,height,sample_aspect_ratio,duration,start_time"
    ":stream_disposition=attached_pic:stream_side_data=rotation:stream_tags=rotate"
)


def _number(value: object) -> float | None:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _rotation(stream: Mapping[str, Any]) -> int:
    for side_data in stream.get("side_data_list") or []:
        value = _number(side_data.get("rotation"))
        if value is not None:
            return round(-value / 90) * 90 % 360
    value = _number((stream.get("tags") or {}).get("rotate"))
    return round(value / 90) * 90 % 360 if value is not None else 0


def _visible_size(stream: Mapping[str, Any], rotation: int) -> tuple[int, int]:
    width, height = stream.get("width"), stream.get("height")
    if not isinstance(width, int) or not isinstance(height, int) or width <= 0 or height <= 0:
        raise VideoScriptioError(ErrorCode.MEDIA_UNREADABLE)
    numerator, _, denominator = str(stream.get("sample_aspect_ratio", "")).partition(":")
    x, y = _number(numerator), _number(denominator)
    if x and y and x > 0 and y > 0 and x != y:
        width = max(1, round(width * x / y))
    return (height, width) if rotation in (90, 270) else (width, height)


class FFprobeMediaProbe:
    def __init__(self, binaries: MediaBinaries, runner: ProcessRunner, limits: MediaLimits) -> None:
        self._binaries = binaries
        self._runner = runner
        self._limits = limits

    def probe(self, source: ValidatedSource) -> Media:
        command = [
                    str(self._binaries.ffprobe),
                    "-v",
                    "error",
                    "-of",
                    "json",
                    "-show_entries",
                    _FIELDS,
                    *restricted_input(source.path),
                ]  # fmt: skip
        try:
            output = self._runner.run(
                command,
                timeout_s=self._limits.probe_timeout_s,
                max_output=1024 * 1024,
            )
            document = json.loads(output.stdout)
        except VideoScriptioError as error:
            if error.code is ErrorCode.ENGINE_FAILED:
                raise VideoScriptioError(ErrorCode.MEDIA_UNREADABLE) from error
            raise
        except ValueError as error:
            raise VideoScriptioError(ErrorCode.MEDIA_UNREADABLE) from error
        return self._to_media(source, document)

    def _to_media(self, source: ValidatedSource, document: Mapping[str, Any]) -> Media:
        streams: Sequence[Mapping[str, Any]] = document.get("streams") or []
        videos = [
            stream
            for stream in streams
            if stream.get("codec_type") == "video"
            and not (stream.get("disposition") or {}).get("attached_pic")
        ]
        if not videos:
            raise VideoScriptioError(ErrorCode.MEDIA_WITHOUT_VIDEO)
        video = videos[0]
        audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)
        container = document.get("format") or {}
        duration = _number(container.get("duration")) or _number(video.get("duration"))
        if duration is None or duration <= 0:
            raise VideoScriptioError(ErrorCode.MEDIA_UNREADABLE)
        rotation = _rotation(video)
        width, height = _visible_size(video, rotation)
        duration_ms = max(1, round(duration * 1000))
        if width * height > self._limits.max_pixels or duration_ms > self._limits.max_duration_ms:
            raise VideoScriptioError(ErrorCode.MEDIA_LIMIT_EXCEEDED)
        return Media(
            id=uuid.uuid4().hex,
            name=source.name,
            source=source.path,
            duration_ms=duration_ms,
            width=width,
            height=height,
            rotation=rotation,
            has_audio=audio is not None,
            origin_ms=round((_number(container.get("start_time")) or 0) * 1000),
            video_codec=str(video.get("codec_name", "")),
            audio_codec=str(audio.get("codec_name", "")) if audio else None,
            size=source.size,
            modified_ns=source.modified_ns,
        )
