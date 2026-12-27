"""Instalar la 0.2.0 encima de la 0.1.0 conserva lo que la persona ya tenía.

El instalador solo reemplaza la carpeta del programa (lo prueba `tools/build.py --probar`). Aquí se
comprueba que el programa nuevo entiende lo que la 0.1.0 dejó en `%LOCALAPPDATA%\\ThunderCup`: el
archivo de preferencias con sus claves de entonces y el modelo liviano en su carpeta propia.
"""

import json
from pathlib import Path

from thundercup.infrastructure.filesystem.preferences import (
    JsonPreferences,
    RememberedFolder,
    RememberedTheme,
    RememberedWindow,
)
from thundercup.infrastructure.transcription.models import MODELS, SMALL, LocalSpeechModels

# Lo que escribía la 0.1.0 (T09a): solo estas dos claves.
V010_KEYS = {"output_dir", "speech_model_folder"}


def small_folder_as_v010(root: Path) -> Path:
    """La carpeta propia con el nombre que le daba la 0.1.0: `<repositorio>-<revisión[:8]>`."""
    folder = root / "modelos" / f"faster-whisper-small-{SMALL.revision[:8]}"
    folder.mkdir(parents=True)
    (folder / "config.json").write_text("{}", "utf8")
    (folder / "vocabulary.txt").write_text("a", "utf8")
    (folder / "tokenizer.json").write_text("{}", "utf8")
    (folder / "model.bin").write_bytes(b"m" * 4096)
    return folder


def write_v010_preferences(path: Path, **values: str) -> None:
    assert set(values) <= V010_KEYS
    path.write_text(json.dumps(values, ensure_ascii=False, indent=2), "utf8")


def models_for(root: Path) -> LocalSpeechModels:
    return LocalSpeechModels(
        root / "modelos", MODELS, JsonPreferences(root / "preferencias.json"), None
    )


def test_the_light_model_the_010_installed_is_still_found_and_in_use(tmp_path):
    folder = small_folder_as_v010(tmp_path)
    write_v010_preferences(tmp_path / "preferencias.json", speech_model_folder="")
    models = models_for(tmp_path)
    used = models.installed()
    assert used is not None and used.folder == str(folder) and used.key == "small"
    offers = {offer.key: offer for offer in models.offers()}
    assert offers["small"].installed and not offers["precise"].installed


def test_a_model_folder_the_person_chose_in_the_010_is_kept(tmp_path):
    mine = tmp_path / "mi-modelo"
    mine.mkdir()
    for name, content in (("config.json", b"{}"), ("vocabulary.json", b"{}"),
                          ("tokenizer.json", b"{}"), ("model.bin", b"m" * 4096)):  # fmt: skip
        (mine / name).write_bytes(content)
    write_v010_preferences(tmp_path / "preferencias.json", speech_model_folder=str(mine))
    used = models_for(tmp_path).installed()
    assert used is not None and used.folder == str(mine) and used.name == "mi-modelo"


def test_the_destination_folder_of_the_010_is_remembered(tmp_path):
    destination = tmp_path / "MisDocumentos"
    destination.mkdir()
    write_v010_preferences(tmp_path / "preferencias.json", output_dir=str(destination))
    preferences = JsonPreferences(tmp_path / "preferencias.json")
    assert RememberedFolder(preferences).recall() == str(destination)
    # lo que la 0.1.0 no conocía simplemente no está: tema y ventana vuelven a sus valores
    assert RememberedTheme(preferences).recall() == ""
    assert RememberedWindow(preferences).recall() == ""


def test_saving_something_new_keeps_the_keys_of_the_010(tmp_path):
    destination = tmp_path / "MisDocumentos"
    destination.mkdir()
    write_v010_preferences(
        tmp_path / "preferencias.json", output_dir=str(destination), speech_model_folder=""
    )
    preferences = JsonPreferences(tmp_path / "preferencias.json")
    RememberedTheme(preferences).remember("dark")
    saved = json.loads((tmp_path / "preferencias.json").read_text("utf8"))
    assert saved["output_dir"] == str(destination) and saved["theme"] == "dark"
    assert "speech_model_folder" in saved
