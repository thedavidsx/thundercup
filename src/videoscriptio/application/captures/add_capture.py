from __future__ import annotations

from videoscriptio.application.captures.store_capture import StoreCapture
from videoscriptio.application.ports.workspace import Workspace
from videoscriptio.domain.captures import Capture, CaptureOrigin
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.media import Media


class AddCapture:
    """Captura manual del instante actual. Nunca se descarta por parecido."""

    def __init__(self, store: StoreCapture) -> None:
        self._store = store

    def execute(self, media: Media, at_ms: int, workspace: Workspace) -> Capture:
        stored = self._store.execute(media, at_ms, CaptureOrigin.MANUAL, workspace)
        if stored is None:
            raise VideoScriptioError(ErrorCode.FRAME_UNAVAILABLE)
        return stored[0]
