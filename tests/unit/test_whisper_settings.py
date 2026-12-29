"""Qué ajustes recibe el proceso de voz según el modelo (D20), sin lanzar el motor."""

import json
from pathlib import Path

import pytest

from videoscriptio.application.ports.transcription import InstalledModel, TranscriptionRequest
from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.infrastructure.transcription.whisper import WhisperTranscriber


class RecordingRunner:
    """Lee el archivo de ajustes en el momento en que se lanzaría el proceso."""

    def __init__(self) -> None:
        self.settings: dict[str, object] = {}
        self.command: list[str] = []

    def stream(self, command, consume, **_options):
        self.command = list(command)
        self.settings = json.loads(Path(command[-1]).read_text("utf8"))
        consume(b'{"kind": "done"}\n')


def settings_for(key: str, tmp_path: Path, hotwords: str = "", **options) -> RecordingRunner:
    runner = RecordingRunner()
    transcriber = WhisperTranscriber(["voz"], runner, 4, 60, **options)
    transcriber.transcribe(
        str(tmp_path / "audio.wav"),
        InstalledModel("modelo", str(tmp_path), key),
        TranscriptionRequest("es", hotwords),
        CancellationSource(),
        lambda _word: None,
    )
    return runner


def test_the_precise_model_keeps_the_context_with_its_guard(tmp_path):
    runner = settings_for("precise", tmp_path)
    assert runner.settings["continuity"] is True
    assert runner.settings["style"] is False  # el ejemplo nunca va con las palabras propias


@pytest.mark.parametrize("key", ["small", ""])
def test_the_light_model_and_a_model_of_the_person_use_no_context(key, tmp_path):
    assert settings_for(key, tmp_path).settings["continuity"] is False


def test_the_names_travel_in_the_settings_file_and_not_on_the_command_line(tmp_path):
    runner = settings_for("precise", tmp_path, "Marcela Soto")
    assert runner.settings["hotwords"] == "Marcela Soto"
    assert all("Marcela" not in part for part in runner.command)


def test_the_settings_file_is_deleted_afterwards(tmp_path):
    settings_for("precise", tmp_path, "Marcela Soto")
    assert not (tmp_path / "voz.json").exists()


def test_the_style_example_can_be_turned_on(tmp_path):
    assert settings_for("precise", tmp_path, style=True).settings["style"] is True


def test_the_opening_example_is_for_the_precise_model_only(tmp_path):
    assert settings_for("precise", tmp_path).settings["opening"] is True
    assert settings_for("small", tmp_path).settings["opening"] is False
    assert settings_for("", tmp_path).settings["opening"] is False
    off = settings_for("precise", tmp_path, opening_models=frozenset())
    assert off.settings["opening"] is False


def test_a_folder_of_the_person_that_is_the_precise_model_gets_the_precise_settings(tmp_path):
    """Una copia propia del modelo preciso es el mismo modelo y recibe la misma mejora."""
    from tests.security.test_model_install import CONTENT_128, own_folder, spec_of
    from videoscriptio.infrastructure.filesystem.preferences import JsonPreferences
    from videoscriptio.infrastructure.transcription.models import LocalSpeechModels

    precise = spec_of(CONTENT_128, "precise", "org/precise")
    models = LocalSpeechModels(
        tmp_path / "m", (precise,), JsonPreferences(tmp_path / "p.json"), None
    )
    folder = own_folder(tmp_path, CONTENT_128, "modelo-preciso")
    used = models.use_folder(str(folder))
    runner = RecordingRunner()
    WhisperTranscriber(["voz"], runner, 4, 60).transcribe(
        str(tmp_path / "audio.wav"),
        used,
        TranscriptionRequest("es", ""),
        CancellationSource(),
        lambda _word: None,
    )
    assert runner.settings["continuity"] is True
    other = own_folder(tmp_path, CONTENT_128 | {"tokenizer.json": b'{"x": 1}'}, "otro")
    assert models.use_folder(str(other)).key == ""
