"""`medir-voz --comparar`: ajustes sobre un audio propio, sin referencia y sin dejar rastros."""

import importlib.util
import sys
import tempfile
import wave
from pathlib import Path

import pytest

from tests.support.synthetic_model import PHRASE, build

pytestmark = pytest.mark.media
TOOL = Path(__file__).parents[2] / "tools" / "measure_voice.py"
VOICE = Path(__file__).parents[1] / "resources" / "voz.ogg"


def load_tool():
    sys.path.insert(0, str(TOOL.parent))
    spec = importlib.util.spec_from_file_location("measure_voice", TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules["measure_voice"] = module
    spec.loader.exec_module(module)
    return module


tool = load_tool()


def temporary_folders():
    return set(Path(tempfile.gettempdir()).glob("videoscriptio-comparar-*"))


@pytest.fixture(scope="module")
def model(tmp_path_factory):
    return build(tmp_path_factory.mktemp("modelo") / "mini")


def test_the_comparison_is_a_readable_file_with_both_settings(settings, model, tmp_path):
    before = temporary_folders()
    target = tool.compare(
        settings, VOICE, str(model), "Modelo de prueba", (0, 10), tmp_path / "salida", language="es"
    )
    assert target == tmp_path / "salida" / "comparacion.txt"
    text = target.read_text("utf-8")
    for label in ("actual", "continuidad+arranque"):
        assert f"=== {label} ===" in text
    assert text.count(PHRASE) >= 2  # la frase del modelo en miniatura, una vez por ajuste
    assert "voz.ogg" in text and "Modelo de prueba" in text and "[00:" in text
    assert "palabras" in text and "comas" in text
    assert temporary_folders() == before  # el tramo extraído se borró


def test_the_cut_takes_only_the_asked_stretch(settings, tmp_path):
    wav = tmp_path / "tramo.wav"
    seconds = tool.prepare(VOICE, wav, settings, 1, 2)
    assert 1.9 < seconds < 2.1
    with wave.open(str(wav)) as source:
        assert (source.getframerate(), source.getnchannels()) == (16_000, 1)


def test_a_failing_setting_is_reported_in_the_file_instead_of_stopping_the_comparison(
    settings, model, tmp_path
):
    target = tool.compare(settings, VOICE, str(tmp_path / "no-hay-modelo"), "X", (0, 5), tmp_path)
    assert target.read_text("utf-8").count("No se pudo transcribir") == 2
