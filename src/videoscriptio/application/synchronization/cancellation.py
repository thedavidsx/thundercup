from __future__ import annotations

from threading import Event

from videoscriptio.domain.errors import ErrorCode, VideoScriptioError


class CancellationSource:
    """La crea quien inicia el trabajo; los motores solo la consultan."""

    def __init__(self) -> None:
        self._event = Event()

    def request(self) -> None:
        self._event.set()

    @property
    def requested(self) -> bool:
        return self._event.is_set()

    def check(self) -> None:
        if self.requested:
            raise VideoScriptioError(ErrorCode.CANCELLED)
