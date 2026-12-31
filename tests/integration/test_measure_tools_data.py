"""Las herramientas de medición nunca crean ni cambian la carpeta de datos de la persona.

Si existiera antes de abrir el programa por primera vez, la migración ya no traería los datos
anteriores. Aquí la «carpeta de la persona» es una de prueba: se redirigen las variables de entorno.
"""

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from tests.support.synthetic_model import PHRASE, build
from videoscriptio.bootstrap.settings import load_settings
from videoscriptio.infrastructure.transcription.models import PRECISE, ModelFile, ModelSpec

pytestmark = pytest.mark.media
TOOLS = Path(__file__).parents[2] / "tools"
VOICE = Path(__file__).parents[1] / "resources" / "voz.ogg"


def load_tool(name):
    sys.path.insert(0, str(TOOLS))
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # los dataclasses lo buscan por su nombre
    spec.loader.exec_module(module)
    return module


voice_tool = load_tool("measure_voice")
captures_tool = load_tool("measure_captures")


@pytest.fixture
def person(tmp_path, monkeypatch):
    """La carpeta de datos que el programa usaría en el equipo, todavía sin crear."""
    base = tmp_path / "perfil"
    base.mkdir()
    monkeypatch.setenv("LOCALAPPDATA", str(base))
    monkeypatch.setenv("XDG_DATA_HOME", str(base))
    folder = load_settings().data_dir
    assert folder.parent == base and not folder.exists()
    return folder


def contents(folder):
    return {
        path.relative_to(folder).as_posix(): path.read_bytes() if path.is_file() else None
        for path in folder.rglob("*")
    }


FILES = {
    "config.json": b"{}",
    "vocabulary.txt": b"hola\n",
    "tokenizer.json": b"{}",
    "model.bin": bytes(4096),
}


def tiny_spec(key):
    files = tuple(
        ModelFile(name, len(data), sha256=hashlib.sha256(data).hexdigest())
        for name, data in FILES.items()
    )
    return ModelSpec(f"Mini {key}", f"prueba/mini-{key}", "0" * 40, files, key=key)


class LocalDownloader:
    def fetch(self, url, consume, offset=0, restart=lambda: None):
        consume(FILES[url.rsplit("/", 1)[-1]])


@pytest.fixture
def tiny_catalog(monkeypatch):
    monkeypatch.setattr(voice_tool, "MODELS", (tiny_spec("small"),))
    monkeypatch.setattr(voice_tool, "HttpsDownloader", LocalDownloader)


def test_a_download_goes_to_the_given_folder_and_never_creates_the_persons_one(
    person, tiny_catalog, tmp_path
):
    downloads = tmp_path / "descargas"
    found = voice_tool.available_models(load_settings(), ["small"], True, downloads)
    name, folder = found["small"]
    assert name == "Mini small" and Path(folder).parent == downloads / "modelos"
    assert (Path(folder) / "model.bin").read_bytes() == FILES["model.bin"]
    assert not person.exists()
    # la segunda corrida lo reutiliza, sin permiso de descarga
    assert voice_tool.available_models(load_settings(), ["small"], False, downloads) == found


def test_what_the_person_already_has_is_read_and_left_as_it_was(person, tiny_catalog, tmp_path):
    installed = person / "modelos" / f"mini-small-{'0' * 8}"
    installed.mkdir(parents=True)
    for name, data in FILES.items():
        (installed / name).write_bytes(data)
    (person / "preferencias.json").write_text(json.dumps({"speech_model_choice": "folder"}))
    before = contents(person)
    downloads = tmp_path / "descargas"
    found = voice_tool.available_models(load_settings(), ["small"], True, downloads)
    assert Path(found["small"][1]) == installed  # ya estaba: no se baja otra vez
    assert not downloads.exists() and contents(person) == before


def test_without_permission_a_missing_model_is_not_downloaded_anywhere(
    person, tiny_catalog, tmp_path, capsys
):
    downloads = tmp_path / "descargas"
    assert voice_tool.available_models(load_settings(), ["small"], False, downloads) == {}
    assert "--descargar" in capsys.readouterr().out
    assert not person.exists() and not downloads.exists()


def test_the_default_download_folder_is_temporary_and_not_the_persons(person):
    import tempfile

    assert voice_tool.DOWNLOADS.parent == Path(tempfile.gettempdir())
    assert person != voice_tool.DOWNLOADS


def run_tool(monkeypatch, tool, *arguments):
    monkeypatch.setattr(sys, "argv", ["herramienta", *arguments])
    tool.main()


@pytest.fixture(scope="module")
def model(tmp_path_factory):
    return build(tmp_path_factory.mktemp("modelo") / "mini")


def test_the_reference_measurement_uses_the_given_model_folder(
    person, model, tmp_path, monkeypatch
):
    """`--modelo` sirve también para medir contra un texto de referencia, no solo al comparar."""
    monkeypatch.setattr(
        voice_tool, "recognize", lambda folder, specs: PRECISE if folder == model else None
    )
    reference = tmp_path / "referencia.txt"
    reference.write_text(PHRASE, "utf-8")
    report = tmp_path / "informe.md"
    run_tool(
        monkeypatch, voice_tool,
        str(VOICE), str(reference), "--modelo", str(model), "--modelos", "precise",
        "--ajustes", "actual", "--sin-controles", "--idioma", "es", "--informe", str(report),
    )  # fmt: skip
    text = report.read_text("utf-8")
    assert f"| {PRECISE.name} | actual |" in text and "falló" not in text
    assert str(model) not in text  # el informe no nombra carpetas de este equipo
    assert not person.exists()


def test_a_folder_that_is_not_the_precise_model_is_rejected_when_measuring(
    person, model, tmp_path, monkeypatch
):
    reference = tmp_path / "referencia.txt"
    reference.write_text(PHRASE, "utf-8")
    with pytest.raises(SystemExit, match="no es el modelo preciso"):
        run_tool(
            monkeypatch, voice_tool,
            str(VOICE), str(reference), "--modelo", str(model), "--modelos", "precise",
        )  # fmt: skip
    assert not person.exists()


def test_a_model_folder_without_asking_for_the_precise_model_is_an_error(
    person, model, tmp_path, monkeypatch, capsys
):
    reference = tmp_path / "referencia.txt"
    reference.write_text(PHRASE, "utf-8")
    with pytest.raises(SystemExit) as stopped:
        run_tool(
            monkeypatch, voice_tool,
            str(VOICE), str(reference), "--modelo", str(model), "--modelos", "small",
        )  # fmt: skip
    assert stopped.value.code == 2 and "precise" in capsys.readouterr().err


def test_measuring_captures_works_outside_the_persons_data_folder(
    person, scenes_video, monkeypatch, capsys
):
    handed: list[Path] = []
    real = captures_tool.build_use_cases

    def spy(settings):
        handed.append(settings.data_dir)
        return real(settings)

    monkeypatch.setattr(captures_tool, "build_use_cases", spy)
    run_tool(monkeypatch, captures_tool, str(scenes_video), "--metodo", "interval")
    assert "encontradas" in capsys.readouterr().out
    assert handed and handed[0] != person and person not in handed[0].parents
    assert not handed[0].exists()  # la carpeta temporal se borra al terminar
    assert not person.exists()
