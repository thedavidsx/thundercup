from __future__ import annotations

from collections.abc import Callable

from videoscriptio.application.ports.images import ImageProcessor
from videoscriptio.application.ports.jobs import Cancellation
from videoscriptio.application.ports.media import FrameReader
from videoscriptio.application.ports.workspace import Workspace
from videoscriptio.domain.captures import Capture, CaptureOrigin
from videoscriptio.domain.media import Media


def capture_id(time_ms: int) -> str:
    """Mismo fotograma, mismo identificador."""
    return f"c{time_ms:09d}"


class StoreCapture:
    """Lee un fotograma y guarda el PNG original y su miniatura en el área de trabajo."""

    def __init__(self, reader: FrameReader, images: ImageProcessor) -> None:
        self._reader = reader
        self._images = images

    def execute(
        self,
        media: Media,
        at_ms: int,
        origin: CaptureOrigin,
        workspace: Workspace,
        cancellation: Cancellation | None = None,
        previous_id: str = "",
        repeated: Callable[[bytes], bool] = lambda _fingerprint: False,
    ) -> tuple[Capture, bytes] | None:
        """Devuelve la captura y su huella, o None si repite la anterior."""
        frame = self._reader.read(media, media.clamp(at_ms), cancellation)
        identifier = capture_id(frame.time_ms)
        if identifier == previous_id:
            return None  # tramo sin cuadros nuevos: es el mismo fotograma
        reduced = self._images.reduce(frame.png)
        if repeated(reduced.fingerprint):
            return None
        capture = Capture(identifier, frame.time_ms, f"{identifier}.png", origin)
        workspace.write(capture.file, frame.png)
        workspace.write(capture.thumbnail, reduced.thumbnail)
        return capture, reduced.fingerprint
