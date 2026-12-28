"""Errores que la aplicación sabe tratar.

Llevan un código estable y nunca el contenido ni la ruta del usuario: el código es lo
único que se registra y la vista decide el texto que muestra.
"""

from __future__ import annotations

from enum import StrEnum


class ErrorCode(StrEnum):
    SOURCE_REMOTE = "source_remote"
    SOURCE_NOT_FOUND = "source_not_found"
    SOURCE_NOT_REGULAR = "source_not_regular"
    SOURCE_EMPTY = "source_empty"
    SOURCE_NOT_READABLE = "source_not_readable"
    SOURCE_UNSUPPORTED = "source_unsupported"
    SOURCE_CHANGED = "source_changed"
    MEDIA_UNREADABLE = "media_unreadable"
    MEDIA_WITHOUT_VIDEO = "media_without_video"
    MEDIA_LIMIT_EXCEEDED = "media_limit_exceeded"
    FRAME_UNAVAILABLE = "frame_unavailable"
    ENGINE_MISSING = "engine_missing"
    ENGINE_FAILED = "engine_failed"
    ENGINE_TIMEOUT = "engine_timeout"
    DESTINATION_EXISTS = "destination_exists"
    DESTINATION_NOT_WRITABLE = "destination_not_writable"
    WORKSPACE_FAILED = "workspace_failed"
    NO_SPACE = "no_space"
    TOO_MANY_CAPTURES = "too_many_captures"
    MODEL_MISSING = "model_missing"
    MODEL_INVALID = "model_invalid"
    DOWNLOAD_FAILED = "download_failed"
    DOWNLOAD_CORRUPT = "download_corrupt"
    AUDIO_UNREADABLE = "audio_unreadable"
    TRANSCRIPTION_FAILED = "transcription_failed"
    EXPORT_EMPTY = "export_empty"
    EXPORT_INVALID = "export_invalid"
    CANCELLED = "cancelled"
    DATA_FOLDER_BLOCKED = "data_folder_blocked"
    DATA_FOLDER_LINKED = "data_folder_linked"
    UNEXPECTED = "unexpected"


class VideoScriptioError(Exception):
    def __init__(self, code: ErrorCode) -> None:
        super().__init__(code.value)
        self.code = code
