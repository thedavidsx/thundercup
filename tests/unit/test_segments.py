import wave

import numpy as np

from videoscriptio.domain.segments import RawSegment, Segment, clean_text, normalize
from videoscriptio.infrastructure.transcription.worker import RATE, read_chunks


def test_normalizes_what_the_engine_returns():
    raw = [
        RawSegment(5000, 9000, " segundo\n texto "),
        RawSegment(-40, 3000, "primero"),
        RawSegment(3000, 3000, "sin duración"),
        RawSegment(4000, 5000, "  "),
        RawSegment(9500, 12_000, "se pasa del final"),
        RawSegment(11_000, 12_000, "fuera"),
    ]
    assert normalize(raw, 10_000) == (
        Segment("s000001", 0, 3000, "primero"),
        Segment("s000002", 5000, 9000, "segundo texto"),
        Segment("s000003", 9500, 10_000, "se pasa del final"),
    )


def test_text_cannot_hide_control_or_direction_marks():
    assert clean_text("a\x00b\u202ec\u200b  d\t") == "abc d"


def test_corrections_do_not_touch_the_original():
    segment = Segment("a", 0, 1, "ola", "hola")
    assert (segment.text, segment.original_text) == ("hola", "ola")
    assert Segment("a", 0, 1, "ola", "").text == ""


def test_long_audio_is_cut_in_silences_without_drift(tmp_path):
    """25 s en tramos de 10 s, buscando el corte en los últimos 4 s."""
    seconds = np.arange(25 * RATE) / RATE
    samples = (8000 * np.sin(2 * np.pi * 220 * seconds)).astype(np.int16)
    samples[int(7.5 * RATE) : 8 * RATE] = 0
    path = tmp_path / "a.wav"
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(RATE)
        output.writeframes(samples.tobytes())
    chunks = list(read_chunks(str(path), chunk_s=10, search_s=4))
    assert chunks[0][0] == 0
    assert 7500 <= chunks[1][0] <= 8000
    joined = np.concatenate([part for _, part in chunks])
    assert np.array_equal((joined * 32768).astype(np.int16), samples)
    position = 0
    for start_ms, part in chunks:
        assert start_ms == position * 1000 // RATE
        position += len(part)
