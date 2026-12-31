"""TC-034: retomar la descarga y distinguir la falla.

El `urllib` y el `http.client` reales hablan con un servidor local: solo se cambia la conexión, que
va a este equipo y sin TLS. Nada sale a la red.
"""

import errno
import http.client
import http.server
import socket
import ssl
import threading
import urllib.request
from pathlib import Path

import pytest

from tests.security.test_model_install import CONTENT, spec_of
from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.infrastructure.filesystem.preferences import JsonPreferences
from videoscriptio.infrastructure.transcription.download import HttpsDownloader
from videoscriptio.infrastructure.transcription.models import LocalSpeechModels

# `model.bin` de varios bloques de lectura, para cortarlo a la mitad.
MODEL = bytes(range(256)) * 3000
FILES = CONTENT | {"model.bin": MODEL}
HALF = len(MODEL) // 2
SPEC = spec_of(FILES, "mini", "org/mini")


class Site:
    """Lo que hace el servidor local y lo que le pidieron: (nombre, cabecera Range)."""

    def __init__(self):
        self.files = dict(FILES)
        self.requests = []
        self.cut = {}  # nombre -> bytes que entrega antes de cortar la conexión
        self.ignore_range = False
        self.status = 0  # responde siempre este error
        self.range_status = 0  # responde este error solo a las peticiones parciales
        self.wrong_range = False  # entrega un tramo que no es el pedido
        self.redirect = False


def handler(site):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            name = self.path.rsplit("/", 1)[-1]
            asked = self.headers.get("Range")
            if site.redirect and "/cdn/" not in self.path:
                self.send_response(302)
                self.send_header("Location", f"https://cdn.invalid/cdn/{name}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            site.requests.append((name, asked))
            if site.status or (asked and site.range_status):
                self.send_response(site.status or site.range_status)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            data = site.files[name]
            start = 0
            if asked and not site.ignore_range:
                start = int(asked.removeprefix("bytes=").rstrip("-"))
                if site.wrong_range:
                    start = 0
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
            else:
                self.send_response(200)
            body = data[start:]
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body[: site.cut.get(name, len(body))])
            self.close_connection = True

        def log_message(self, *_args):
            return None

    return Handler


@pytest.fixture
def site():
    value = Site()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler(value))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    value.port = server.server_address[1]
    yield value
    server.shutdown()
    server.server_close()


class Loopback(urllib.request.HTTPSHandler):
    """Atiende `https:` con la conexión que diga la prueba, antes que el manejador real."""

    handler_order = 50

    def __init__(self, connection):
        super().__init__()
        self.connection = connection

    def https_open(self, req):
        return self.do_open(self.connection, req)


def plain(port):
    def connect(_host, timeout=None, **_kwargs):
        return http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)

    return connect


def failing(error):
    """Una conexión que falla al abrirse, como lo haría el sistema."""

    class Failing(http.client.HTTPConnection):
        def connect(self):
            raise error

    return Failing


@pytest.fixture
def downloader(monkeypatch):
    def build(connection):
        monkeypatch.setenv("no_proxy", "*")
        value = HttpsDownloader()
        value._opener.add_handler(Loopback(connection))
        return value

    return build


@pytest.fixture
def store(tmp_path, site, downloader):
    preferences = JsonPreferences(tmp_path / "p.json")
    return LocalSpeechModels(
        tmp_path / "modelos", (SPEC,), preferences, downloader(plain(site.port))
    )


def install(models, progress=lambda _f: None, cancellation=None):
    models.install("mini", progress, cancellation or CancellationSource())


def fails(models):
    with pytest.raises(VideoScriptioError) as caught:
        install(models)
    return caught.value


def installed_files(models):
    folder = models.installed().folder
    return {name: (Path(folder) / name).read_bytes() for name in FILES}


@pytest.mark.parametrize("ignore_range", [False, True])
def test_retry_after_a_cut_asks_only_for_the_rest_and_passes_the_fingerprint(
    store, site, ignore_range
):
    site.cut["model.bin"] = HALF
    assert fails(store).code is ErrorCode.DOWNLOAD_OFFLINE
    assert store.installed() is None
    site.cut.clear()
    site.requests.clear()
    site.ignore_range = ignore_range
    seen = []
    install(store, seen.append)
    assert site.requests == [("model.bin", f"bytes={HALF}-")]
    assert installed_files(store) == FILES
    assert seen[-1] == 1.0 and max(seen) <= 1.0


def test_the_rest_can_arrive_in_several_cuts(store, site):
    site.cut["model.bin"] = 100_000
    for _ in range(2):
        assert fails(store).code is ErrorCode.DOWNLOAD_OFFLINE
    site.cut.clear()
    site.requests.clear()
    install(store)
    assert site.requests == [("model.bin", "bytes=200000-")]
    assert installed_files(store) == FILES


@pytest.mark.parametrize("behaviour", ["range_status", "wrong_range"])
def test_a_server_that_does_not_serve_the_rest_makes_the_file_start_over(store, site, behaviour):
    site.cut["model.bin"] = HALF
    fails(store)
    site.cut.clear()
    site.requests.clear()
    setattr(site, behaviour, 416 if behaviour == "range_status" else True)
    install(store)
    assert site.requests == [("model.bin", f"bytes={HALF}-"), ("model.bin", None)]
    assert installed_files(store) == FILES


def test_the_rest_is_requested_through_a_redirect(store, site):
    site.redirect = True
    site.cut["model.bin"] = HALF
    fails(store)
    site.cut.clear()
    site.requests.clear()
    install(store)
    assert site.requests == [("model.bin", f"bytes={HALF}-")]


def test_a_complete_file_of_the_wrong_length_is_discarded_and_not_resumed(store, site, tmp_path):
    site.files["model.bin"] = MODEL[:-10]  # el servidor lo entrega entero, pero no es el esperado
    assert fails(store).code is ErrorCode.DOWNLOAD_CORRUPT
    assert not list((tmp_path / "modelos").rglob("model.bin"))


def test_a_saved_file_that_was_altered_is_discarded_and_downloaded_again(store, site, tmp_path):
    site.cut["model.bin"] = HALF
    fails(store)
    saved = next((tmp_path / "modelos").rglob("tokenizer.json"))
    saved.write_bytes(b"[]")  # mismo tamaño que el original
    site.cut.clear()
    site.requests.clear()
    install(store)
    assert site.requests == [("tokenizer.json", None), ("model.bin", f"bytes={HALF}-")]
    assert installed_files(store) == FILES


def test_an_altered_partial_file_fails_the_whole_fingerprint_and_starts_over(store, site, tmp_path):
    site.cut["model.bin"] = HALF
    fails(store)
    partial = next((tmp_path / "modelos").rglob("model.bin"))
    partial.write_bytes(b"X" + partial.read_bytes()[1:])
    site.cut.clear()
    assert fails(store).code is ErrorCode.DOWNLOAD_CORRUPT
    assert not partial.exists() and store.installed() is None
    site.requests.clear()
    install(store)
    assert site.requests == [("model.bin", None)]
    assert installed_files(store) == FILES


@pytest.mark.parametrize("status", [404, 502])
def test_an_error_answer_keeps_its_code_and_what_was_downloaded(store, site, status, tmp_path):
    site.cut["model.bin"] = HALF
    fails(store)
    site.status = status
    error = fails(store)
    assert (error.code, error.http_status) == (ErrorCode.DOWNLOAD_HTTP, status)
    assert next((tmp_path / "modelos").rglob("model.bin")).stat().st_size == HALF


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        (ssl.SSLCertVerificationError(1, "certificate verify failed"), "download_certificate"),
        (socket.gaierror(11001, "getaddrinfo failed"), "download_offline"),
        (OSError(errno.ENETUNREACH, "network is unreachable"), "download_offline"),
        (TimeoutError("timed out"), "download_offline"),
        (ssl.SSLError(1, "wrong version number"), "download_failed"),
    ],
)
def test_each_connection_failure_has_its_own_code(downloader, failure, code):
    with pytest.raises(VideoScriptioError) as caught:
        downloader(failing(failure)).fetch("https://huggingface.co/x", print)
    assert (caught.value.code, caught.value.http_status) == (code, None)


def test_nobody_listening_is_no_connection(downloader):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    with pytest.raises(VideoScriptioError) as caught:
        downloader(plain(port)).fetch("https://huggingface.co/x", print)
    assert caught.value.code is ErrorCode.DOWNLOAD_OFFLINE


def test_a_full_disk_while_writing_is_no_space_and_not_a_network_failure(downloader, site):
    def full(_chunk):
        raise OSError(errno.ENOSPC, "disco lleno")

    with pytest.raises(OSError) as caught:
        downloader(plain(site.port)).fetch("https://huggingface.co/x/model.bin", full)
    assert caught.value.errno == errno.ENOSPC


def test_certificate_verification_is_never_turned_off():
    handlers = [
        h for h in HttpsDownloader()._opener.handlers if isinstance(h, urllib.request.HTTPSHandler)
    ]
    assert len(handlers) == 1
    context = getattr(handlers[0], "_context", None) or ssl._create_default_https_context()
    assert context.verify_mode is ssl.CERT_REQUIRED and context.check_hostname
