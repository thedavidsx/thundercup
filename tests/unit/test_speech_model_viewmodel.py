"""Pantalla de modelos de voz: qué hay, qué se usa y qué dice cuando algo no sirve."""

import pytest

from tests.security.test_model_install import (
    CONTENT,
    CONTENT_128,
    SPEC,
    SPEC_128,
    Server,
    spec_of,
)
from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.application.transcription.manage_model import ManageSpeechModel
from videoscriptio.infrastructure.filesystem.preferences import JsonPreferences
from videoscriptio.infrastructure.logging.events import LoggingJournal
from videoscriptio.infrastructure.transcription.models import PRECISE, SMALL, LocalSpeechModels
from videoscriptio.presentation.viewmodels.background import BackgroundTasks
from videoscriptio.presentation.viewmodels.speech_model import SpeechModelViewModel, format_size


@pytest.fixture
def make(qapp, tmp_path):
    def build(specs=(PRECISE, SMALL), content=None):
        preferences = JsonPreferences(tmp_path / "p.json")
        models = LocalSpeechModels(
            tmp_path / "modelos", specs, preferences, Server(content or CONTENT)
        )
        tasks = BackgroundTasks()
        manage = ManageSpeechModel(models, LoggingJournal())
        return SpeechModelViewModel(tasks, manage), models, tasks

    return build


def folder_with(tmp_path, content, name="propio"):
    folder = tmp_path / name
    folder.mkdir()
    for file, data in content.items():
        (folder / file).write_bytes(data)
    return folder


def settle(vm, qtbot, busy=lambda vm: False):
    qtbot.wait(20)
    qtbot.waitUntil(lambda: not vm.downloading and not busy(vm), timeout=5000)


def test_two_models_are_offered_with_size_license_and_a_plain_difference(make):
    vm, _, _ = make()
    precise, small = vm.rows
    assert precise.title == "Precisa (recomendada)" and small.title == "Liviana"
    assert "1,6 GB" in precise.detail and "486 MB" in small.detail
    assert "Entiende mejor" in precise.detail and "rápida" in small.detail
    assert (precise.status, precise.action) == ("No instalado", "download")
    assert precise.action_text == "Descargar (1,6 GB)"
    consent = vm.consent_detail("precise")
    for expected in ("large-v3 turbo", "1,6 GB", "MIT", "huggingface.co/mobiuslabsgmbh", "modelos"):
        assert expected in consent
    assert "no salen de este equipo" in consent
    assert not vm.available and "Elige uno" in vm.text


def test_sizes_are_written_the_way_people_read_them():
    assert format_size(1_621_665_983) == "1,6 GB"
    assert format_size(485_000_000) == "485 MB"


def test_nothing_is_installed_until_the_person_accepts_and_the_one_downloaded_goes_in_use(
    make, qtbot
):
    vm, _, _ = make((SPEC_128, SPEC), {"mini": CONTENT, "grande": CONTENT_128})
    assert not vm.available
    vm.install("mini")
    assert vm.downloading == "mini" and "Descargando" in vm.text
    settle(vm, qtbot)
    assert vm.available and vm.text.startswith("Modelo en uso: ")
    assert [row.in_use for row in vm.rows] == [False, True]
    assert vm.rows[1].status == "En uso" and vm.rows[1].action == ""
    assert vm.rows[0].action == "download"
    assert vm.notice.startswith("Ahora se usa:")


def test_a_second_model_can_be_chosen_without_downloading_again(make, qtbot):
    vm, _, _ = make((SPEC_128, SPEC), {"mini": CONTENT, "grande": CONTENT_128})
    for key in ("mini", "grande"):
        vm.install(key)
        settle(vm, qtbot)
    assert [row.in_use for row in vm.rows] == [True, False]
    assert vm.rows[1].action == "use" and vm.rows[1].status == "Instalado en este equipo"
    vm.choose("mini")
    qtbot.waitUntil(lambda: vm.rows[1].in_use, timeout=5000)
    assert vm.rows[0].action == "use"


def test_cancelling_a_download_says_so_and_keeps_images_available(make, qtbot):
    vm, _, _ = make()
    vm.install("small")
    vm.cancel()
    settle(vm, qtbot)
    assert "cancelada" in vm.error and not vm.available


def test_a_corrupt_download_is_explained_and_discarded(make, qtbot):
    vm, _models, _ = make((SPEC,), CONTENT | {"model.bin": b"x" * 5000})
    vm.install("mini")
    settle(vm, qtbot)
    assert "no coincide" in vm.error and not vm.available
    assert not any(row.in_use for row in vm.rows)


def test_a_file_that_is_not_model_bin_is_refused_before_touching_anything(make, tmp_path):
    vm, _, _ = make()
    vm.use_file(str(folder_with(tmp_path, CONTENT) / "config.json"))
    assert vm.error == "Elige el archivo model.bin del modelo."
    vm.use_file("")  # cancelar el selector no cambia nada
    assert not vm.available


def test_choosing_the_model_bin_of_a_complete_folder_uses_that_folder(make, tmp_path, qtbot):
    vm, _, _ = make()
    folder = folder_with(tmp_path, CONTENT, "mi modelo")
    vm.use_file(str(folder / "model.bin"))
    qtbot.waitUntil(lambda: vm.available, timeout=5000)
    assert vm.text == "Modelo en uso: «mi modelo», un modelo de tu equipo"
    assert vm.notice == "Ahora se usa: «mi modelo», un modelo de tu equipo."
    assert vm.error == "" and not any(row.in_use for row in vm.rows)


def test_a_folder_that_is_the_precise_model_is_shown_and_treated_as_such(make, tmp_path, qtbot):
    precise = spec_of(CONTENT_128, "precise", "org/precise")
    vm, models, _ = make((precise,), CONTENT_128)
    folder = folder_with(tmp_path, CONTENT_128, "modelo-preciso")
    vm.use_file(str(folder / "model.bin"))
    qtbot.waitUntil(lambda: vm.available, timeout=5000)
    assert vm.text == "Modelo en uso: Precisa (precise)"
    assert vm.notice == "Ahora se usa: Precisa (precise)."
    assert [(row.in_use, row.status, row.action) for row in vm.rows] == [(True, "En uso", "")]
    models.record_speed("precise", 41.0)  # la velocidad se guarda con la clave del catálogo
    again, _, _ = make((precise,), CONTENT_128)
    assert "unos 41 s por cada minuto" in again.rows[0].detail


def test_a_folder_that_does_not_work_says_exactly_what_it_lacks(make, tmp_path, qtbot):
    vm, _, _ = make()
    partial = folder_with(tmp_path, {"model.bin": b"\1" * 5000, "config.json": b"{}"}, "casi")
    vm.use_file(str(partial / "model.bin"))
    qtbot.waitUntil(lambda: bool(vm.error), timeout=5000)
    assert "Le falta: vocabulary.json (o vocabulary.txt), tokenizer.json." in vm.error
    assert not vm.available and "Sigues usando" not in vm.error


def test_a_failed_attempt_keeps_the_model_that_was_in_use(make, tmp_path, qtbot):
    vm, _, _ = make()
    good = folder_with(tmp_path, CONTENT, "bueno")
    vm.use_file(str(good / "model.bin"))
    qtbot.waitUntil(lambda: vm.available, timeout=5000)
    bad = folder_with(tmp_path, {"model.bin": b"\1" * 5000}, "malo")
    vm.use_file(str(bad / "model.bin"))
    qtbot.waitUntil(lambda: bool(vm.error), timeout=5000)
    assert "Sigues usando el modelo anterior." in vm.error
    assert vm.text.startswith("Modelo en uso: «bueno»")


def test_the_speed_appears_only_after_it_was_measured(make):
    vm, models, _ = make()
    assert "tardó" not in vm.rows[0].detail and "tardó" not in vm.rows[1].detail
    models.record_speed("precise", 41.4)
    models.record_speed("small", 0.4)
    vm = SpeechModelViewModel(BackgroundTasks(), ManageSpeechModel(models, LoggingJournal()))
    assert "unos 41 s por cada minuto de audio" in vm.rows[0].detail
    assert "menos de 1 s por cada minuto" in vm.rows[1].detail


def test_a_second_download_while_one_runs_is_ignored(make, qtbot):
    vm, _, _ = make((SPEC_128, SPEC), {"mini": CONTENT, "grande": CONTENT_128})
    vm.install("mini")
    vm.install("grande")
    assert vm.downloading == "mini"
    settle(vm, qtbot)
    assert vm.rows[0].action == "download"


def test_the_cancellation_type_is_what_the_viewmodel_hands_to_the_download(make):
    vm, _, _ = make()
    vm.cancel()
    assert isinstance(vm._cancellation, CancellationSource) and vm._cancellation.requested
