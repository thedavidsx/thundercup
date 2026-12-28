from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from videoscriptio.application.captures.store_capture import StoreCapture
from videoscriptio.application.ports.images import ChangeDetector, ImageProcessor
from videoscriptio.application.ports.jobs import Cancellation, Progress, ProgressSink, Stage
from videoscriptio.application.ports.workspace import Workspace
from videoscriptio.domain.captures import (
    Capture,
    CaptureOrigin,
    interval_instants,
    merge_instants,
)
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.media import Media
from videoscriptio.domain.options import CaptureMethod, ExtractionOptions


@dataclass(frozen=True, slots=True)
class CaptureLimits:
    max_captures: int = 2000
    # Un PNG de pantalla ocupa mucho menos; uno de cámara ronda los 2 bytes por píxel.
    bytes_per_pixel: int = 2
    nearby_ms: int = 1500


class ExtractCaptures:
    def __init__(
        self,
        store: StoreCapture,
        detector: ChangeDetector,
        images: ImageProcessor,
        limits: CaptureLimits,
    ) -> None:
        self._store = store
        self._detector = detector
        self._images = images
        self._limits = limits

    def execute(
        self,
        media: Media,
        options: ExtractionOptions,
        workspace: Workspace,
        sink: ProgressSink,
        cancellation: Cancellation,
        collect: Callable[[Capture], None],
    ) -> None:
        """Entrega cada captura apenas está en disco, para conservarla si algo falla después."""
        plan = self._plan(media, options, sink, cancellation)
        if len(plan) > self._limits.max_captures:
            raise VideoScriptioError(ErrorCode.TOO_MANY_CAPTURES)
        if not plan:
            return
        size = media.width * media.height * self._limits.bytes_per_pixel
        workspace.ensure_space(size * len(plan))
        last_id, last_fingerprint = "", b""
        for number, (instant, origin) in enumerate(plan):
            sink.report(Progress(Stage.EXTRACTING_CAPTURES, number / len(plan)))

            def repeated(fingerprint: bytes, previous: bytes = last_fingerprint) -> bool:
                # Solo contra la anterior: lo que vuelve más tarde puede ser relevante.
                return (
                    options.skip_similar
                    and bool(previous)
                    and self._images.similar(previous, fingerprint)
                )

            stored = self._store.execute(
                media, instant, origin, workspace, cancellation, last_id, repeated
            )
            if stored is None:
                continue
            capture, last_fingerprint = stored
            last_id = capture.id
            collect(capture)
        sink.report(Progress(Stage.EXTRACTING_CAPTURES, 1.0))

    def _plan(
        self,
        media: Media,
        options: ExtractionOptions,
        sink: ProgressSink,
        cancellation: Cancellation,
    ) -> list[tuple[int, CaptureOrigin]]:
        if options.method is CaptureMethod.MANUAL:
            return []
        cadence: list[int] = []
        if options.method.uses_interval:
            cadence = interval_instants(media.duration_ms, options.interval_ms)
            if len(cadence) > self._limits.max_captures:
                raise VideoScriptioError(ErrorCode.TOO_MANY_CAPTURES)
        if options.method is CaptureMethod.INTERVAL:
            return [(instant, CaptureOrigin.INTERVAL) for instant in cadence]
        changes = self._detector.detect(
            media,
            cancellation,
            lambda fraction: sink.report(Progress(Stage.DETECTING_CHANGES, fraction)),
        )
        return merge_instants(cadence, changes, self._limits.nearby_ms)
