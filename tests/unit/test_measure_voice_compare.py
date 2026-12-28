"""Las partes de `--comparar` que no necesitan motor: el tramo, el texto y el modelo."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

from videoscriptio.domain.phrases import RawWord

TOOL = Path(__file__).parents[2] / "tools" / "measure_voice.py"


def load_tool():
    sys.path.insert(0, str(TOOL.parent))
    spec = importlib.util.spec_from_file_location("measure_voice", TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules["measure_voice"] = module
    spec.loader.exec_module(module)
    return module


tool = load_tool()


def run_of(*texts):
    words = [RawWord(i * 1000, i * 1000 + 800, text) for i, text in enumerate(texts)]
    return tool.Run(words=words, seconds=30.0)


def test_the_stretch_is_start_and_length_and_never_more_than_three_minutes():
    assert tool.parse_fragment("60:180", tool.MAX_COMPARE_S) == (60, 180)
    assert tool.parse_fragment("0:5.5") == (0, 5.5)
    for bad in ("60:181", "60:300"):
        with pytest.raises(SystemExit, match="3 minutos"):
            tool.parse_fragment(bad, tool.MAX_COMPARE_S)
    for bad in ("60", "a:b", "-1:10", "10:0", "1:2:3"):
        with pytest.raises(SystemExit):
            tool.parse_fragment(bad, tool.MAX_COMPARE_S)


def test_the_file_lists_each_setting_with_counts_and_paragraphs_with_time():
    text = tool.render_comparison(
        "reunión.mp4",
        60,
        120,
        "Whisper large-v3 turbo",
        [
            ("actual", run_of(" Hola", " a", " todos")),
            ("continuidad+arranque", run_of(" Hola,", " a", " todos.", " ¿Listos?")),
        ],
    )
    assert "Archivo: reunión.mp4" in text and "desde el segundo 60, 120 segundos" in text
    assert "=== actual ===" in text and "=== continuidad+arranque ===" in text
    assert "3 palabras · 0 comas · 0 puntos · 0 preguntas · 15 s por minuto de audio" in text
    assert "4 palabras · 1 comas · 1 puntos · 1 preguntas" in text
    assert "[00:00] Hola, a todos. ¿Listos?" in text
    assert text.endswith("\n")


def test_a_setting_that_failed_says_so_and_the_rest_continue():
    broken = tool.Run(error="código 1")
    text = tool.render_comparison("a.mp4", 0, 60, "M", [("actual", broken), ("x", run_of(" Hola"))])
    assert "No se pudo transcribir (código 1)." in text and "1 palabras" in text


def test_the_compared_settings_are_the_two_the_product_can_use():
    """La continuidad sola ya no existe (T13): el proceso de voz la descarta sin ejemplo."""
    assert tool.COMPARE_SETTINGS == ("actual", "continuidad+arranque")
    assert tool.SETTINGS["continuidad+arranque"] == {
        "style": False,
        "continuity": True,
        "opening": True,
    }
    assert "continuidad" not in tool.SETTINGS
    for given in tool.SETTINGS.values():  # ningún ajuste pide continuidad sin ejemplo
        assert not given["continuity"] or given.get("opening") or given["style"]


def test_only_the_precise_model_folder_is_accepted(tmp_path):
    with pytest.raises(SystemExit, match="no es el modelo preciso"):
        tool.precise_model(None, tmp_path, False)


def test_comparing_needs_a_stretch_and_a_folder_and_an_existing_file(tmp_path):
    base = [sys.executable, str(TOOL)]
    cases = [
        ["--comparar", str(tmp_path / "a.mp4")],  # sin tramo ni salida
        ["--comparar", str(tmp_path / "a.mp4"), "--fragmento", "0:60", "--salida", str(tmp_path)],
    ]
    for arguments in cases:
        result = subprocess.run(
            [*base, *arguments], capture_output=True, text=True, timeout=120, check=False
        )
        assert result.returncode == 2, result.stdout
