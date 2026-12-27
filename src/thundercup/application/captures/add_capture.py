from __future__ import annotations

from thundercup.application.captures.store_capture import StoreCapture
from thundercup.application.ports.workspace import Workspace
from thundercup.domain.captures import Capture, CaptureOrigin
from thundercup.domain.errors import ErrorCode, ThunderCupError
from thundercup.domain.media import Media


class AddCapture:
    """Captura manual del instante actual. Nunca se descarta por parecido."""

    def __init__(self, store: StoreCapture) -> None:
        self._store = store

    def execute(self, media: Media, at_ms: int, workspace: Workspace) -> Capture:
        stored = self._store.execute(media, at_ms, CaptureOrigin.MANUAL, workspace)
        if stored is None:
            raise ThunderCupError(ErrorCode.FRAME_UNAVAILABLE)
        return stored[0]
