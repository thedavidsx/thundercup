"""La herramienta que compara modelos y ajustes de voz: sus cuentas son puras y se comprueban."""

import importlib.util
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).parents[2] / "tools" / "measure_voice.py"


def load_tool():
    sys.path.insert(0, str(TOOL.parent))
    spec = importlib.util.spec_from_file_location("measure_voice", TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules["measure_voice"] = module  # los dataclasses lo buscan por su nombre
    spec.loader.exec_module(module)
    return module


tool = load_tool()


def test_tokens_drop_the_marks_and_keep_them_aside():
    tokens = tool.tokenize("Hola, ¿cómo estás? Bien.")
    assert [t.word for t in tokens] == ["hola", "cómo", "estás", "bien"]
    assert [t.marks for t in tokens] == [",", "", "?", "."]


def test_the_error_rate_counts_replaced_missing_and_extra_words():
    reference = tool.tokenize("uno dos tres cuatro")
    assert tool.word_error_rate(reference, tool.tokenize("uno dos tres cuatro")) == 0
    assert tool.word_error_rate(reference, tool.tokenize("uno dos tres")) == 0.25
    assert tool.word_error_rate(reference, tool.tokenize("uno dos cinco cuatro")) == 0.25
    assert tool.word_error_rate(reference, tool.tokenize("uno dos tres cuatro cinco")) == 0.25


def test_an_accent_that_is_missing_is_an_error():
    assert tool.word_error_rate(tool.tokenize("camión"), tool.tokenize("camion")) == 1


def test_the_marks_are_scored_by_the_word_they_follow():
    reference = tool.tokenize("Ayer, llegó tarde. ¿Quién abrió? Nadie.")
    good, _ = tool.punctuation(reference, tool.tokenize("Ayer, llegó tarde. ¿Quién abrió? Nadie."))
    assert (good[","].hits, good["."].hits, good["?"].hits) == (1, 2, 1)
    assert good[","].recall == 1
    assert good[","].precision == 1


def test_a_missing_mark_lowers_recall_and_an_extra_one_lowers_precision():
    reference = tool.tokenize("uno, dos. tres, cuatro.")
    heard = tool.tokenize("uno dos. tres, cuatro, cinco.")
    scores, _ = tool.punctuation(reference, heard)
    assert scores[","].expected == 2
    assert scores[","].hits == 1
    assert scores[","].precision == 0.5
    assert scores["."].recall == 0.5


def test_a_text_with_no_marks_has_no_rate_to_report():
    scores, quarters = tool.punctuation(tool.tokenize("uno dos"), tool.tokenize("uno dos"))
    assert scores[","].recall is None
    assert quarters == [None, None, None, None]


def test_the_quarters_show_whether_the_marks_hold_as_the_audio_advances():
    text = " ".join(f"palabra{i}{',' if i % 2 else ''}" for i in range(40))
    reference = tool.tokenize(text)
    # Se pierden los signos de la segunda mitad.
    heard = tool.tokenize(
        " ".join(f"palabra{i}{',' if i % 2 and i < 20 else ''}" for i in range(40))
    )
    _, quarters = tool.punctuation(reference, heard)
    assert quarters[:2] == [1.0, 1.0]
    assert quarters[2:] == [0.0, 0.0]


def test_the_example_is_detected_in_a_result():
    from videoscriptio.domain.phrases import RawWord
    from videoscriptio.domain.voice_prompt import example_for

    example = example_for("es")
    leaked = tool.Run(words=[RawWord(0, 1000, " " + example)])
    clean = tool.Run(words=[RawWord(0, 1000, " Hola a todos, bienvenidos.")])
    assert tool.example_echoes(leaked, example)
    assert not tool.example_echoes(clean, example)


def test_the_reference_text_is_laid_out_evenly_to_show_a_stretch():
    words = tool._reference_words("uno dos tres cuatro", 1)
    assert [w.text for w in words] == [" uno", " dos", " tres", " cuatro"]
    assert words[1].start_ms == 15_000


def test_noise_is_mixed_at_the_requested_ratio(tmp_path):
    import wave

    import numpy as np

    source, target = tmp_path / "limpio.wav", tmp_path / "ruidoso.wav"
    tone = 0.3 * np.sin(2 * np.pi * 220 * np.arange(tool.RATE * 3) / tool.RATE)
    tool.write_wav(source, tone)
    tool.add_noise(source, target, 10)
    with wave.open(str(target)) as wav:
        mixed = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16) / 32768
    noise = mixed - tone
    ratio = 20 * np.log10(np.sqrt(np.mean(tone**2)) / np.sqrt(np.mean(noise**2)))
    assert 9 < ratio < 11


def test_the_tool_starts():
    result = subprocess.run(
        [sys.executable, str(TOOL), "--help"],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "--sintetizar" in result.stdout
