"""S08: consentimiento, origen fijo e integridad."""

import hashlib
import json
import shutil
import sys
import urllib.error

import pytest

from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.application.transcription.manage_model import ManageSpeechModel
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.infrastructure.filesystem.preferences import JsonPreferences
from videoscriptio.infrastructure.filesystem.workspace import FREE_MARGIN
from videoscriptio.infrastructure.logging.events import LoggingJournal
from videoscriptio.infrastructure.transcription.download import HttpsDownloader, _HttpsOnly
from videoscriptio.infrastructure.transcription.models import (
    MODELS,
    PRECISE,
    SMALL,
    LocalSpeechModels,
    ModelFile,
    ModelSpec,
    is_model_folder,
    missing_files,
    recognize,
)

CONTENT = {
    "config.json": b"{}",
    "vocabulary.txt": b"a\nb",
    "tokenizer.json": b"{}",
    "model.bin": b"\1" * 5000,
}
# Un modelo de 128 bandas: su configuración lista 100 idiomas y exige preprocessor_config.json.
CONTENT_128 = {
    "config.json": json.dumps({"lang_ids": list(range(100))}).encode(),
    "preprocessor_config.json": b'{"feature_size": 128}',
    "tokenizer.json": b"{}",
    "vocabulary.json": b"[]",
    "model.bin": b"\2" * 5000,
}


def blob(content):
    data = b"blob %d\0" % len(content) + content
    return hashlib.sha1(data, usedforsecurity=False).hexdigest()


def spec_of(content, key, repository):
    return ModelSpec(
        key, repository, "0123456789abcdef",
        tuple(
            ModelFile(name, len(data), sha256=hashlib.sha256(data).hexdigest())
            if name == "model.bin"
            else ModelFile(name, len(data), git_blob=blob(data))
            for name, data in content.items()
        ),
        key=key,
    )  # fmt: skip


SPEC = spec_of(CONTENT, "mini", "org/mini")
SPEC_128 = spec_of(CONTENT_128, "grande", "org/grande")


def make_folder_link(link, target):
    """Una unión en Windows (no pide permisos); un enlace simbólico en los demás."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


class Server:
    """`content` son los archivos de un modelo («mini»), o {repositorio: archivos} para varios."""

    def __init__(self, content, fail_on="", on_chunk=lambda: None):
        nested = isinstance(next(iter(content.values())), dict)
        self.files = content if nested else {"mini": content}
        self.fail_on, self.on_chunk = fail_on, on_chunk
        self.urls = []

    def fetch(self, url, consume, offset=0, restart=lambda: None):
        self.urls.append(url)
        repository = url.split("/resolve/")[0].rsplit("/", 1)[-1]
        name = url.rsplit("/", 1)[-1]
        data = self.files[repository][name]
        for start in range(offset, len(data), 1000):
            self.on_chunk()
            consume(data[start : start + 1000])
            if name == self.fail_on:
                raise VideoScriptioError(ErrorCode.DOWNLOAD_FAILED)


def store(tmp_path, server, specs=(SPEC,)):
    preferences = JsonPreferences(tmp_path / "p.json")
    return LocalSpeechModels(tmp_path / "modelos", specs, preferences, server)


def install(models, key="mini", cancellation=None, progress=lambda _f: None):
    ManageSpeechModel(models, LoggingJournal()).install(
        key, consented=True, on_progress=progress, cancellation=cancellation or CancellationSource()
    )


def test_nothing_is_downloaded_without_consent(tmp_path):
    server = Server(CONTENT)
    with pytest.raises(PermissionError):
        ManageSpeechModel(store(tmp_path, server), LoggingJournal()).install(
            "mini", consented=False, on_progress=print, cancellation=CancellationSource()
        )
    assert server.urls == []


def test_installs_a_pinned_and_verified_model(tmp_path):
    server, seen = Server(CONTENT), []
    models = store(tmp_path, server)
    assert models.installed() is None
    install(models, progress=seen.append)
    assert models.installed().name == "mini"
    assert seen[-1] == 1.0
    assert all(
        url.startswith("https://huggingface.co/org/mini/resolve/0123456789abcdef/")
        for url in server.urls
    )


@pytest.mark.parametrize("name", list(CONTENT))
def test_altered_content_is_discarded(tmp_path, name):
    altered = CONTENT | {name: CONTENT[name][:-1] + b"X"}
    models = store(tmp_path, Server(altered))
    with pytest.raises(VideoScriptioError) as caught:
        install(models)
    assert caught.value.code is ErrorCode.DOWNLOAD_CORRUPT
    assert models.installed() is None
    assert not list((tmp_path / "modelos").rglob(name))  # el alterado no queda


@pytest.mark.parametrize("name", list(CONTENT_128))
def test_altered_content_of_a_128_band_model_is_discarded_including_the_preprocessor(
    tmp_path, name
):
    altered = CONTENT_128 | {name: CONTENT_128[name][:-1] + b"X"}
    models = store(tmp_path, Server({"grande": altered}), (SPEC_128,))
    with pytest.raises(VideoScriptioError) as caught:
        install(models, "grande")
    assert caught.value.code is ErrorCode.DOWNLOAD_CORRUPT
    assert models.installed() is None
    assert not list((tmp_path / "modelos").rglob(name))


def test_an_oversized_file_stops_early(tmp_path):
    with pytest.raises(VideoScriptioError) as caught:
        install(store(tmp_path, Server(CONTENT | {"model.bin": b"\1" * 50_000})))
    assert caught.value.code is ErrorCode.DOWNLOAD_CORRUPT


def test_an_interrupted_download_keeps_what_it_has_and_a_cancelled_one_leaves_nothing(tmp_path):
    models = store(tmp_path, Server(CONTENT, fail_on="model.bin"))
    with pytest.raises(VideoScriptioError) as caught:
        install(models)
    assert caught.value.code is ErrorCode.DOWNLOAD_FAILED
    assert models.installed() is None
    [partial] = (tmp_path / "modelos").iterdir()
    assert {path.name for path in partial.iterdir()} == set(CONTENT)
    assert (partial / "model.bin").stat().st_size == 1000
    source = CancellationSource()
    models = store(tmp_path, Server(CONTENT, on_chunk=source.request))
    with pytest.raises(VideoScriptioError) as caught:
        install(models, cancellation=source)
    assert caught.value.code is ErrorCode.CANCELLED
    assert list((tmp_path / "modelos").iterdir()) == []


def test_only_encrypted_transport():
    with pytest.raises(VideoScriptioError):
        HttpsDownloader().fetch("http://huggingface.co/x", print)
    with pytest.raises(VideoScriptioError):
        HttpsDownloader().fetch("file:///etc/passwd", print)
    with pytest.raises(urllib.error.URLError):
        _HttpsOnly().redirect_request(None, None, 302, "", {}, "http://otro/x")


def own_folder(tmp_path, content, name="propio"):
    folder = tmp_path / name
    folder.mkdir()
    for file, data in content.items():
        (folder / file).write_bytes(data)
    return folder


# Otro modelo cualquiera de la persona: no coincide con ninguno del catálogo.
OTHER = CONTENT | {"tokenizer.json": b'{"otro": true}'}


def test_a_local_model_must_be_complete(tmp_path):
    folder = own_folder(tmp_path, OTHER)
    models = store(tmp_path, Server(CONTENT))
    assert models.use_folder(str(folder)).folder == str(folder)
    assert models.installed().name == "propio"
    (folder / "tokenizer.json").unlink()  # el motor lo pediría por red
    assert models.installed() is None
    with pytest.raises(VideoScriptioError):
        models.use_folder(str(folder))


def test_a_128_band_model_without_its_preprocessor_is_rejected_and_the_engine_would_assume_80(
    tmp_path,
):
    folder = own_folder(tmp_path, CONTENT_128)
    assert is_model_folder(folder)
    (folder / "preprocessor_config.json").unlink()
    assert not is_model_folder(folder)
    assert missing_files(folder) == ("preprocessor_config.json",)
    with pytest.raises(VideoScriptioError) as caught:
        store(tmp_path, Server(CONTENT)).use_folder(str(folder))
    assert caught.value.code is ErrorCode.MODEL_INVALID


def test_a_small_model_does_not_need_a_preprocessor(tmp_path):
    assert is_model_folder(own_folder(tmp_path, CONTENT))


def test_the_person_is_told_exactly_what_a_folder_lacks(tmp_path):
    models = store(tmp_path, Server(CONTENT))
    empty = tmp_path / "vacia"
    empty.mkdir()
    assert models.missing_files(str(empty)) == (
        "config.json",
        "vocabulary.json (o vocabulary.txt)",
        "tokenizer.json",
        "model.bin",
    )
    partial = own_folder(tmp_path, {k: v for k, v in CONTENT.items() if k != "model.bin"}, "casi")
    assert models.missing_files(str(partial)) == ("model.bin",)
    assert models.missing_files(str(own_folder(tmp_path, CONTENT, "completa"))) == ()
    assert models.missing_files("relativa/ruta") and models.missing_files("//servidor/modelo")


def test_a_tiny_or_unreadable_model_bin_counts_as_missing(tmp_path):
    folder = own_folder(tmp_path, CONTENT | {"model.bin": b"x"})
    assert missing_files(folder) == ("model.bin",)
    (folder / "config.json").write_bytes(b"no es json")
    assert "config.json" in missing_files(folder)


def test_the_published_models_are_fully_pinned():
    for spec in MODELS:
        assert len(spec.revision) == 40
        assert all(len(file.sha256) == 64 or len(file.git_blob) == 40 for file in spec.files)
        assert next(f for f in spec.files if f.name == "model.bin").sha256
    assert [spec.key for spec in MODELS] == ["precise", "small"]
    assert PRECISE.recommended and not SMALL.recommended


def test_the_precise_model_is_the_one_in_the_ticket():
    assert PRECISE.repository == "mobiuslabsgmbh/faster-whisper-large-v3-turbo"
    assert PRECISE.revision == "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf"
    assert PRECISE.license == "MIT"
    sizes = {file.name: file.size for file in PRECISE.files}
    assert sizes == {
        "config.json": 2263,
        "preprocessor_config.json": 340,
        "tokenizer.json": 2710337,
        "vocabulary.json": 1068114,
        "model.bin": 1617884929,
    }
    model = next(file for file in PRECISE.files if file.name == "model.bin")
    assert model.sha256 == "e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da"
    assert PRECISE.url(model) == (
        "https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo/resolve/"
        "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf/model.bin"
    )


def test_two_models_can_live_side_by_side_and_the_person_picks(tmp_path):
    content = {"mini": CONTENT, "grande": CONTENT_128}
    models = store(tmp_path, Server(content), (SPEC_128, SPEC))
    assert [(o.key, o.installed) for o in models.offers()] == [("grande", False), ("mini", False)]
    install(models, "mini")
    assert models.installed().key == "mini"
    install(models, "grande")
    assert models.installed().key == "grande"  # el que se acaba de bajar queda en uso
    assert [o.installed for o in models.offers()] == [True, True]
    assert models.choose("mini").key == "mini" and models.installed().key == "mini"
    with pytest.raises(VideoScriptioError) as caught:
        store(tmp_path / "otra", Server(content), (SPEC,)).choose("mini")
    assert caught.value.code is ErrorCode.MODEL_MISSING
    with pytest.raises(VideoScriptioError):
        models.choose("no-existe")


def test_with_no_choice_the_most_precise_installed_is_used_and_a_removed_choice_falls_back(
    tmp_path,
):
    content = {"mini": CONTENT, "grande": CONTENT_128}
    models = store(tmp_path, Server(content), (SPEC_128, SPEC))
    install(models, "mini")
    install(models, "grande")
    JsonPreferences(tmp_path / "p.json").set("speech_model_choice", "")
    assert models.installed().key == "grande"
    models.choose("mini")
    for item in (tmp_path / "modelos").iterdir():
        if item.name.startswith("grande"):
            for child in item.iterdir():
                child.unlink()
            item.rmdir()
    assert models.installed().key == "mini"


def test_a_chosen_folder_wins_until_the_person_picks_one_of_the_two(tmp_path):
    models = store(tmp_path, Server(CONTENT))
    install(models, "mini")
    folder = own_folder(tmp_path, OTHER, "mio")
    assert models.use_folder(str(folder)).name == "mio"
    assert models.installed().name == "mio" and models.installed().key == ""
    assert models.choose("mini").key == "mini"


# --- una carpeta propia que es un modelo del catálogo


def test_a_folder_that_is_a_catalog_model_gets_its_name_key_and_speed(tmp_path):
    """Una copia propia de un modelo del catálogo recibe lo mismo que el modelo bajado."""
    models = store(tmp_path, Server(CONTENT))
    folder = own_folder(tmp_path, CONTENT, "modelo-preciso")
    used = models.use_folder(str(folder))
    assert (used.name, used.key, used.folder) == ("mini", "mini", str(folder))
    assert models.installed() == used
    assert [o.installed for o in models.offers()] == [False]  # no está en la carpeta de modelos
    models.record_speed(used.key, 30.0)
    assert models.speed(models.installed().key) == 30.0


def test_the_recognition_tells_the_two_models_apart(tmp_path):
    models = store(tmp_path, Server(CONTENT), (SPEC_128, SPEC))
    assert models.use_folder(str(own_folder(tmp_path, CONTENT_128, "a"))).key == "grande"
    assert models.use_folder(str(own_folder(tmp_path, CONTENT, "b"))).key == "mini"


@pytest.mark.parametrize(
    "change",
    [
        {"tokenizer.json": b'{"otro": true}'},  # otro tamaño
        {"config.json": b"{ }"},  # otro tamaño
        {"vocabulary.txt": b"a\nc"},  # mismo tamaño, otro contenido: la huella lo delata
        {"model.bin": b"\1" * 4999},  # model.bin de otro tamaño
    ],
)
def test_a_folder_that_differs_from_the_catalog_stays_a_plain_own_folder(tmp_path, change):
    models = store(tmp_path, Server(CONTENT))
    used = models.use_folder(str(own_folder(tmp_path, CONTENT | change, "distinta")))
    assert (used.name, used.key) == ("distinta", "")


def test_the_recognition_does_not_read_model_bin(tmp_path):
    """De `model.bin` solo se mira el tamaño: leer 1,6 GB tardaría y la carpeta es de la persona."""
    models = store(tmp_path, Server(CONTENT))
    same_size = own_folder(tmp_path, CONTENT | {"model.bin": b"\x09" * 5000}, "mismo-tamano")
    assert models.use_folder(str(same_size)).key == "mini"


def test_a_missing_file_is_not_recognized(tmp_path):
    folder = own_folder(tmp_path, CONTENT, "copia")
    (folder / "vocabulary.txt").unlink()
    assert recognize(folder, (SPEC,)) is None
    assert recognize(tmp_path / "no-existe", (SPEC,)) is None


def test_the_published_models_can_be_recognized_by_four_or_three_small_fingerprints(tmp_path):
    """Los archivos reales no se versionan: se comprueba qué huellas usaría el reconocimiento."""
    assert {f.name for f in PRECISE.files if f.git_blob} == {
        "config.json",
        "preprocessor_config.json",
        "tokenizer.json",
        "vocabulary.json",
    }
    assert {f.name for f in SMALL.files if f.git_blob} == {
        "config.json",
        "vocabulary.txt",
        "tokenizer.json",
    }
    assert recognize(tmp_path, MODELS) is None


def test_speed_is_known_only_after_a_measurement(tmp_path):
    models = store(tmp_path, Server(CONTENT))
    assert models.speed("mini") is None
    models.record_speed("mini", 12.345)
    assert models.speed("mini") == 12.35
    models.record_speed("desconocido", 5.0)
    models.record_speed("mini", -3.0)
    assert models.speed("desconocido") is None and models.speed("mini") == 12.35
    JsonPreferences(tmp_path / "p.json").set("speech_speed_mini", "no es un número")
    assert models.speed("mini") is None


def test_damaged_preferences_are_ignored(tmp_path):
    path = tmp_path / "p.json"
    preferences = JsonPreferences(path)
    for content in ("{", "[1]", json.dumps({"a": 3})):
        path.write_text(content)
        assert preferences.get("a") == ""
    preferences.set("a", "ñ")
    assert preferences.get("a") == "ñ"


# --- retomar lo que quedó a medias


def interrupted(tmp_path):
    with pytest.raises(VideoScriptioError):
        install(store(tmp_path, Server(CONTENT, fail_on="model.bin")))
    [partial] = (tmp_path / "modelos").iterdir()
    return partial


def test_the_space_needed_to_resume_counts_only_what_is_missing(tmp_path, monkeypatch):
    interrupted(tmp_path)
    missing = len(CONTENT["model.bin"]) - 1000
    usage = shutil.disk_usage(tmp_path)
    monkeypatch.setattr(
        shutil, "disk_usage", lambda _p: usage._replace(free=FREE_MARGIN + missing - 1)
    )
    with pytest.raises(VideoScriptioError) as caught:
        install(store(tmp_path, Server(CONTENT)))
    assert caught.value.code is ErrorCode.NO_SPACE
    monkeypatch.setattr(shutil, "disk_usage", lambda _p: usage._replace(free=FREE_MARGIN + missing))
    models = store(tmp_path, Server(CONTENT))
    install(models)
    assert models.installed().key == "mini"


def test_cancelling_while_the_saved_files_are_checked_removes_them(tmp_path):
    partial = interrupted(tmp_path)
    source = CancellationSource()
    server = Server(CONTENT)
    with pytest.raises(VideoScriptioError) as caught:
        install(store(tmp_path, server), cancellation=source, progress=lambda _f: source.request())
    assert caught.value.code is ErrorCode.CANCELLED
    assert server.urls == [] and not partial.exists()


def test_a_link_left_among_the_saved_files_is_not_followed(tmp_path):
    partial = interrupted(tmp_path)
    outside = tmp_path / "testigo"
    outside.write_bytes(b"ajeno")
    (partial / "model.bin").unlink()
    try:
        (partial / "model.bin").symlink_to(outside)
    except OSError:
        pytest.skip("este usuario no puede crear enlaces")
    models = store(tmp_path, Server(CONTENT))
    install(models)
    assert outside.read_bytes() == b"ajeno" and models.installed().key == "mini"


def test_a_partial_folder_that_is_a_link_is_refused(tmp_path):
    outside = tmp_path / "ajena"
    outside.mkdir()
    (outside / "testigo").write_bytes(b"ajeno")
    (tmp_path / "modelos").mkdir()
    partial = tmp_path / "modelos" / "mini-01234567.parcial"
    try:
        make_folder_link(partial, outside)
    except OSError:
        pytest.skip("este equipo no deja crear enlaces a carpetas")
    with pytest.raises(VideoScriptioError) as caught:
        install(store(tmp_path, Server(CONTENT)))
    assert caught.value.code is ErrorCode.WORKSPACE_FAILED
    assert [path.name for path in outside.iterdir()] == ["testigo"]
