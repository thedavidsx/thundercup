from __future__ import annotations

import struct

import cv2
import numpy as np

from videoscriptio.application.ports.images import ReducedImage
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.infrastructure.image_processing.changes import (
    Gray,
    Thresholds,
    compare,
    reduced_size,
)

_THUMBNAIL_SIDE = 480


class OpenCvImageProcessor:
    def __init__(self, thresholds: Thresholds) -> None:
        self._limits = thresholds

    def reduce(self, png: bytes) -> ReducedImage:
        image = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise VideoScriptioError(ErrorCode.FRAME_UNAVAILABLE)
        height, width = image.shape[:2]
        small = image
        if max(width, height) > _THUMBNAIL_SIDE:
            size = reduced_size(width, height, _THUMBNAIL_SIDE)
            small = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
        _, jpeg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 85])
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        size = reduced_size(width, height, self._limits.long_side)
        gray = cv2.GaussianBlur(cv2.resize(gray, size, interpolation=cv2.INTER_AREA), (3, 3), 0)
        return ReducedImage(jpeg.tobytes(), struct.pack("<HH", *size) + gray.tobytes())

    def similar(self, first: bytes, second: bytes) -> bool:
        change = compare(_image(first), _image(second), self._limits.level)
        return change.largest < self._limits.local_area and change.total < self._limits.total_area


def _image(fingerprint: bytes) -> Gray:
    width, height = struct.unpack("<HH", fingerprint[:4])
    return np.frombuffer(fingerprint, np.uint8, offset=4).reshape(height, width)
