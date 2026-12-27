"""Comparación de imágenes y detección de cambios. Umbrales y mediciones: D11."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import cv2
import numpy as np
from numpy.typing import NDArray

Gray = NDArray[np.uint8]
Mask = NDArray[np.bool_]


@dataclass(frozen=True, slots=True)
class Thresholds:
    long_side: int = 320
    samples_per_second: int = 4
    # Diferencia mínima de gris: por debajo es ruido de compresión.
    level: int = 20
    # Mancha continua más grande: un aviso pasa, un puntero no.
    local_area: float = 0.0035
    # Suma de manchas chicas: texto que cambia en muchos sitios.
    total_area: float = 0.02
    # Quieto: lo que se mueve entre muestras es una parte menor de lo que cambió.
    settled_share: float = 0.25
    settled_samples: int = 2
    # Movimiento continuo en buena parte de la imagen: una toma de vez en cuando.
    moving_area: float = 0.35
    moving_wait_ms: int = 3000
    moving_gap_ms: int = 5000
    # Con esta parte en movimiento constante ya es una filmación: se espacia más.
    filming_area: float = 0.10
    filming_gap_ms: int = 10_000
    # Zona que se mueve casi siempre (una cámara en la esquina): no cuenta como novedad.
    heat_step: float = 0.15
    hot: float = 0.3
    # Volver a lo que se vio hace poco no es algo nuevo; tras este plazo, sí.
    memory_ms: int = 10_000


@dataclass(frozen=True, slots=True)
class Change:
    total: float
    largest: float


def reduced_size(width: int, height: int, long_side: int) -> tuple[int, int]:
    scale = long_side / max(width, height)
    return max(2, round(width * scale)), max(2, round(height * scale))


def compare(first: Gray, second: Gray, level: int, ignore: Mask | None = None) -> Change:
    """Fracción de la imagen que cambió, en total y en la mancha más grande."""
    mask = (cv2.absdiff(first, second) > level).astype(np.uint8)
    if ignore is not None:
        mask[ignore] = 0
    total = int(mask.sum())
    if total == 0:
        return Change(0.0, 0.0)
    # Une trazos vecinos, como las letras de un aviso, y cuenta solo lo que de verdad cambió.
    joined = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    _, labels = cv2.connectedComponents(joined)
    largest = int(np.max(np.bincount(labels[mask > 0].astype(np.int64))))
    return Change(total / mask.size, largest / mask.size)


class ChangeTracker:
    """Recibe muestras en orden y anota cuándo quedó estable una imagen distinta."""

    def __init__(self, thresholds: Thresholds) -> None:
        self._limits = thresholds
        self._reference: Gray | None = None
        self._previous: Gray | None = None
        self._recent: deque[tuple[int, Gray]] = deque(maxlen=8)
        self._changed_at: int | None = None
        self._settled: list[int] = []
        self._last_taken = 0
        self._moving_since: int | None = None
        self._heat: NDArray[np.float32] | None = None
        self.instants: list[int] = []

    def _significant(self, change: Change) -> bool:
        return change.largest >= self._limits.local_area or change.total >= self._limits.total_area

    def _busy_area(self, previous: Gray, frame: Gray) -> Mask:
        """Píxeles que cambiaron en buena parte de las últimas muestras."""
        moved = (cv2.absdiff(previous, frame) > self._limits.level).astype(np.uint8)
        moved = cv2.dilate(moved, np.ones((5, 5), np.uint8)).astype(np.uint8)
        heat = np.zeros(frame.shape, np.float32) if self._heat is None else self._heat
        step = np.float32(self._limits.heat_step)
        self._heat = heat * (1 - step) + moved.astype(np.float32) * step
        return np.asarray(self._heat > self._limits.hot)

    def push(self, time_ms: int, frame: Gray) -> None:
        limits = self._limits
        frame = cv2.GaussianBlur(frame, (3, 3), 0).astype(np.uint8)
        if self._reference is None or self._previous is None:
            self._take(time_ms, frame)
            self._previous = frame
            return
        busy = self._busy_area(self._previous, frame)
        change = compare(self._reference, frame, limits.level, busy)
        motion = compare(self._previous, frame, limits.level, busy)
        self._previous = frame
        share = float(busy.mean())
        filming = share >= limits.filming_area
        gap = limits.filming_gap_ms if filming else limits.moving_gap_ms
        rested = time_ms - self._last_taken >= gap
        if share >= limits.moving_area:
            # Se mueve casi todo, como al filmar: una toma cada tanto si ya se ve otra cosa.
            if self._moving_since is None:
                self._moving_since = time_ms
            whole = compare(self._reference, frame, limits.level)
            # La espera deja pasar una transición, que también mueve todo un momento.
            lasting = time_ms - self._moving_since >= limits.moving_wait_ms
            if lasting and rested and whole.total >= limits.moving_area:
                self._take(time_ms, frame)
            return
        self._moving_since = None
        if not self._significant(change):
            self._changed_at = None
            self._settled.clear()
            return
        if self._changed_at is None:
            self._changed_at = time_ms
        shifting = self._significant(motion)
        moving = filming or shifting
        if shifting and motion.total > limits.settled_share * change.total:
            self._settled.clear()
            return
        self._settled.append(time_ms)
        if len(self._settled) < limits.settled_samples:
            return
        if not moving:
            self._take(self._settled[0], frame, busy)
        elif rested:
            self._take(time_ms, frame, busy)

    def _take(self, time_ms: int, frame: Gray, busy: Mask | None = None) -> None:
        if self._recent and self._changed_at is not None:
            # La imagen anterior estuvo a la vista hasta que empezó este cambio.
            self._recent[-1] = (self._changed_at, self._recent[-1][1])
        known = any(
            time_ms - seen_at <= self._limits.memory_ms
            and not self._significant(compare(image, frame, self._limits.level, busy))
            for seen_at, image in self._recent
        )
        self._reference = frame
        self._changed_at = None
        self._settled.clear()
        self._recent.append((time_ms, frame))
        if not known:
            self._last_taken = time_ms
            self.instants.append(time_ms)
