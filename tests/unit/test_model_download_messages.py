"""TC-034: cada falla de la descarga tiene su mensaje, se puede reintentar y queda registrada."""

import errno
import logging

import pytest

from tests.security.test_model_install import CONTENT, SPEC, Server
from videoscriptio.application.transcription.manage_model import ManageSpeechModel
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.infrastructure.filesystem.preferences import JsonPreferences
from videoscriptio.infrastructure.logging.events import LoggingJournal
from videoscriptio.infrastructure.transcription.models import LocalSpeechModels
from videoscriptio.presentation.viewmodels.background import BackgroundTasks
from videoscriptio.presentation.viewmodels.speech_model import SpeechModelViewModel


class Failing(Server):
    """Falla en `model.bin` con lo que se le indique; con `error = None` descarga bien."""

    def __init__(self, error):
        super().__init__(CONTENT)
        self.error = error

    def fetch(self, url, consume, offset=0, restart=lambda: None):
        if self.error is not None and url.endswith("model.bin"):
            raise self.error
        super().fetch(url, consume, offset, restart)


@pytest.fixture
def make(qapp, tmp_path):
    def build(error):
        server = Failing(error)
        preferences = JsonPreferences(tmp_path / "p.json")
        models = LocalSpeechModels(tmp_path / "modelos", (SPEC,), preferences, server)
        manage = ManageSpeechModel(models, LoggingJournal())
        return SpeechModelViewModel(BackgroundTasks(), manage), server

    return build


def run(vm, qtbot, action):
    action()
    qtbot.waitUntil(lambda: not vm.downloading, timeout=5000)


def error_of(code, status=None):
    return VideoScriptioError(code, status)


FAILURES = [
    (error_of(ErrorCode.DOWNLOAD_OFFLINE), "No hay conexión"),
    (error_of(ErrorCode.DOWNLOAD_CERTIFICATE), "certificado"),
    (error_of(ErrorCode.DOWNLOAD_HTTP, 502), "error 502"),
    (OSError(errno.ENOSPC, "disco lleno"), "No hay espacio"),
]


@pytest.mark.parametrize(("error", "expected"), FAILURES)
def test_each_failure_has_its_own_message_and_offers_to_retry(make, qtbot, error, expected):
    vm, _ = make(error)
    run(vm, qtbot, lambda: vm.install("mini"))
    assert expected in vm.error
    assert all(other not in vm.error for _, other in FAILURES if other != expected)
    assert vm.retry_key == "mini" and not vm.available


def test_retry_finishes_the_download_without_asking_for_what_it_already_has(make, qtbot):
    vm, server = make(error_of(ErrorCode.DOWNLOAD_OFFLINE))
    run(vm, qtbot, lambda: vm.install("mini"))
    server.error = None
    server.urls.clear()
    run(vm, qtbot, vm.retry)
    assert vm.available and vm.error == "" and vm.retry_key == ""
    assert [url.rsplit("/", 1)[-1] for url in server.urls] == ["model.bin"]


def test_without_a_failed_download_there_is_nothing_to_retry(make, qtbot):
    vm, server = make(None)
    vm.retry()
    assert not vm.downloading and server.urls == []


def test_cancelling_is_not_a_failure_to_retry(make, qtbot):
    vm, _ = make(None)
    vm.install("mini")
    vm.cancel()
    qtbot.waitUntil(lambda: not vm.downloading, timeout=5000)
    assert "cancelada" in vm.error and vm.retry_key == ""


def test_choosing_another_model_withdraws_the_retry(make, qtbot, tmp_path):
    vm, _ = make(error_of(ErrorCode.DOWNLOAD_OFFLINE))
    run(vm, qtbot, lambda: vm.install("mini"))
    vm.use_file(str(tmp_path / "config.json"))
    assert vm.retry_key == ""


def test_the_log_keeps_the_kind_of_failure_and_the_http_code_only(make, qtbot, caplog, tmp_path):
    vm, _ = make(error_of(ErrorCode.DOWNLOAD_HTTP, 502))
    with caplog.at_level(logging.INFO, logger="videoscriptio"):
        run(vm, qtbot, lambda: vm.install("mini"))
    assert [r.getMessage() for r in caplog.records] == [
        "download_failed code=download_http http=502"
    ]
    for private in ("https", "huggingface", str(tmp_path), "model.bin"):
        assert private not in caplog.text


def test_a_cancelled_download_is_not_logged_as_a_failure(make, qtbot, caplog):
    vm, _ = make(None)
    with caplog.at_level(logging.INFO, logger="videoscriptio"):
        vm.install("mini")
        vm.cancel()
        qtbot.waitUntil(lambda: not vm.downloading, timeout=5000)
    assert "download_failed" not in caplog.text
