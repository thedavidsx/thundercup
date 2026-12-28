"""Escenas dibujadas a mano, a 4 muestras por segundo y 320 × 180."""

import cv2
import numpy as np
import pytest

from videoscriptio.infrastructure.image_processing.changes import ChangeTracker, Thresholds
from videoscriptio.infrastructure.image_processing.processor import OpenCvImageProcessor

RATE = 4


def desk():
    """Una pantalla con ventanas y líneas de texto."""
    image = np.full((180, 320), 235, np.uint8)
    cv2.rectangle(image, (20, 20), (200, 160), 255, -1)
    for row in range(30, 150, 8):
        cv2.line(image, (28, row), (150 + row % 40, row), 60, 1)
    return image


def detect(draw, seconds, noise=0):
    tracker = ChangeTracker(Thresholds())
    random = np.random.default_rng(1)
    for number in range(seconds * RATE):
        frame = draw(number / RATE).astype(np.int16)
        if noise:
            frame += random.integers(-noise, noise + 1, frame.shape, dtype=np.int16)
        tracker.push(number * 1000 // RATE, np.clip(frame, 0, 255).astype(np.uint8))
    return tracker.instants


def with_cursor(image, t):
    x, y = int(40 + 60 * t) % 300, int(90 + 50 * np.sin(t))
    cv2.fillPoly(image, [np.array([[x, y], [x, y + 8], [x + 6, y + 6]], np.int32)], 0)
    return image


def test_cursor_and_noise_alone_are_not_a_change():
    assert detect(lambda t: with_cursor(desk(), t), 20, noise=6) == [0]


def test_a_brief_notice_is_caught_once():
    def draw(t):
        image = with_cursor(desk(), t)
        if 5 <= t < 7:
            cv2.rectangle(image, (220, 140), (310, 168), 40, -1)
            cv2.putText(image, "Aviso", (228, 158), cv2.FONT_HERSHEY_SIMPLEX, 0.4, 250, 1)
        return image

    instants = detect(draw, 15)
    assert instants[0] == 0
    assert len(instants) == 2  # el aviso; al irse no se repite la pantalla anterior
    assert 5000 <= instants[1] < 7000


def test_a_scene_seen_long_ago_counts_again():
    def draw(t):
        return np.full((180, 320), 40 if 3 <= t < 20 else 200, np.uint8)

    instants = detect(draw, 24)
    assert len(instants) == 3
    assert instants[2] >= 20_000


def test_a_transition_is_captured_when_it_settles():
    def draw(t):
        level = np.clip((t - 4) / 1.5, 0, 1)
        return np.uint8(desk() * (1 - level) + 30 * level)

    instants = detect(draw, 10)
    assert len(instants) == 2
    assert instants[1] >= 5250


def test_slides_are_found_beside_a_moving_camera():
    random = np.random.default_rng(3)

    def draw(t):
        image = desk()
        if t >= 6:
            image[20:160, 20:200] = 90
            cv2.putText(image, "Dos", (60, 100), cv2.FONT_HERSHEY_SIMPLEX, 1.5, 255, 3)
        image[4:44, 260:316] = cv2.resize(
            random.integers(60, 200, (5, 7), np.uint8), (56, 40), interpolation=cv2.INTER_LINEAR
        )
        return image

    instants = detect(draw, 14)
    assert any(6000 <= instant <= 7000 for instant in instants)
    assert len(instants) <= 3


def test_continuous_motion_is_bounded():
    pattern = np.random.default_rng(5).integers(0, 255, (180, 1600), np.uint8)
    pattern = cv2.GaussianBlur(pattern, (0, 0), 6)
    pattern = cv2.normalize(pattern, None, 0, 255, cv2.NORM_MINMAX)

    def draw(t):
        start = int(t * 20)
        return pattern[:, start : start + 320]

    instants = detect(draw, 60)
    assert 3 <= len(instants) <= 7
    assert min(np.diff(instants)) >= 3000


def test_fingerprints_tell_a_cursor_from_a_notice():
    processor = OpenCvImageProcessor(Thresholds())

    def fingerprint(image):
        big = cv2.resize(image, (1280, 720), interpolation=cv2.INTER_NEAREST)
        return processor.reduce(cv2.imencode(".png", big)[1].tobytes()).fingerprint

    notice = desk()
    cv2.rectangle(notice, (220, 140), (310, 168), 40, -1)
    base = fingerprint(desk())
    assert processor.similar(base, fingerprint(with_cursor(desk(), 3)))
    assert not processor.similar(base, fingerprint(notice))


@pytest.mark.parametrize("shape", [(720, 1280), (1280, 720), (90, 120)])
def test_thumbnails_are_bounded_and_keep_their_shape(shape):
    png = cv2.imencode(".png", np.zeros((*shape, 3), np.uint8))[1].tobytes()
    reduced = OpenCvImageProcessor(Thresholds()).reduce(png)
    thumb = cv2.imdecode(np.frombuffer(reduced.thumbnail, np.uint8), cv2.IMREAD_COLOR)
    assert max(thumb.shape[:2]) <= 480
    assert abs(thumb.shape[1] / thumb.shape[0] - shape[1] / shape[0]) < 0.02
