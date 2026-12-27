"""Límites de S03. Los valores y su medición están en docs/decisiones.md."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class MediaLimits:
    max_pixels: int = 8192 * 4320
    max_duration_ms: int = 12 * 60 * 60 * 1000
    probe_timeout_s: float = 30
    index_timeout_s: float = 300
    frame_timeout_s: float = 60
    audio_timeout_s: float = 1800
    detection_timeout_s: float = 12 * 60 * 60
    max_index_bytes: int = 256 * 1024 * 1024
