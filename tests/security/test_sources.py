"""S01 y S02: qué entra, y con qué argumentos llega a FFmpeg."""

import http.server
import os
import threading
from pathlib import Path

import pytest

from videoscriptio.bootstrap.composition import build_use_cases
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.media import Media
from videoscriptio.infrastructure.media.arguments import restricted_input
from videoscriptio.infrastructure.media.binaries import locate_binaries
from videoscriptio.infrastructure.media.process import ProcessRunner
from videoscriptio.infrastructure.security.source_validator import (
    LocalSourceValidator,
    ensure_unchanged,
)

MP4 = b"\x00\x00\x00\x18ftypisom" + b"\0" * 32


def rejection(source: str) -> ErrorCode:
    with pytest.raises(VideoScriptioError) as caught:
        LocalSourceValidator().validate(source)
    return caught.value.code


@pytest.mark.parametrize(
    "source",
    [
        "http://127.0.0.1/v.mp4", "HTTPS://x/v.mp4", "file:///etc/passwd", "concat:a.mp4|b.mp4",
        "\\\\servidor\\v.mp4", "//servidor/v.mp4", "\\\\.\\PhysicalDrive0", "\\\\?\\C:\\v.mp4",
        "rtsp://cam/1", "data:video/mp4;base64,AAAA",
    ],
)  # fmt: skip
def test_remote_and_device_sources_are_rejected(source):
    assert rejection(source) is ErrorCode.SOURCE_REMOTE


def test_rejects_what_is_not_a_video_file(tmp_path):
    empty = tmp_path / "vacio.mp4"
    empty.touch()
    fake = tmp_path / "texto.mp4"
    fake.write_text("#EXTM3U\n#EXTINF:1,\nhttp://127.0.0.1/a.ts\n")
    assert rejection(str(empty)) is ErrorCode.SOURCE_EMPTY
    assert rejection(str(fake)) is ErrorCode.SOURCE_UNSUPPORTED
    assert rejection(str(tmp_path)) is ErrorCode.SOURCE_NOT_REGULAR
    assert rejection(str(tmp_path / "no-existe.mp4")) is ErrorCode.SOURCE_NOT_FOUND
    assert rejection("") is ErrorCode.SOURCE_NOT_FOUND


def test_accepts_difficult_names(tmp_path):
    path = tmp_path / "clase nº 3 — ñandú & $(calc) %d 'x'.mp4"
    path.write_bytes(MP4)
    assert LocalSourceValidator().validate(str(path)).name == path.name


def imported(path: Path) -> Media:
    source = LocalSourceValidator().validate(str(path))
    return Media(
        "a", source.name, source.path, 1000, 1, 1, 0, False,
        size=source.size, modified_ns=source.modified_ns,
    )  # fmt: skip


def changed(media: Media) -> ErrorCode:
    with pytest.raises(VideoScriptioError) as caught:
        ensure_unchanged(media)
    return caught.value.code


def test_the_imported_file_keeps_its_size_and_date(tmp_path):
    path = tmp_path / "v.mp4"
    path.write_bytes(MP4)
    media = imported(path)
    ensure_unchanged(media)
    date = (media.modified_ns, media.modified_ns)

    path.write_bytes(MP4 + b"x")  # otro tamaño con la misma fecha
    os.utime(path, ns=date)
    assert changed(media) is ErrorCode.SOURCE_CHANGED

    path.write_bytes(MP4)  # el mismo tamaño con otra fecha
    os.utime(path, ns=(media.modified_ns + 2_000_000_000,) * 2)
    assert changed(media) is ErrorCode.SOURCE_CHANGED

    path.unlink()
    assert changed(media) is ErrorCode.SOURCE_NOT_FOUND
    path.mkdir()
    assert changed(media) is ErrorCode.SOURCE_CHANGED


def test_a_link_left_in_its_place_is_not_followed(tmp_path):
    path, elsewhere = tmp_path / "v.mp4", tmp_path / "otro.mp4"
    path.write_bytes(MP4)
    media = imported(path)
    path.rename(elsewhere)  # mismo tamaño y fecha, pero ya no está en su sitio
    try:
        path.symlink_to(elsewhere)
    except OSError as error:  # en Windows hace falta el permiso o el modo desarrollador
        pytest.skip(f"este usuario no puede crear enlaces simbólicos: {error}")
    assert changed(media) is ErrorCode.SOURCE_CHANGED


@pytest.mark.media
def test_playlists_never_reach_the_network(binaries, tmp_path):
    """Aunque la firma se saltara, FFmpeg no abre listas ni direcciones."""
    hits = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_error(404)

        def log_message(self, *args): ...

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}/a.ts"
    playlist = tmp_path / "lista.mp4"
    playlist.write_text(f"#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\n{address}\n")
    concat = tmp_path / "concat.mp4"
    concat.write_text(f"ffconcat version 1.0\nfile '{address}'\n")
    try:
        for path in (playlist, concat):
            command = [str(binaries.ffprobe), "-v", "error", *restricted_input(str(path))]
            with pytest.raises(VideoScriptioError):
                ProcessRunner().run(command, timeout_s=10, max_output=1000)
    finally:
        server.shutdown()
    assert hits == []


@pytest.mark.media
def test_difficult_names_work_end_to_end(settings, scenes_video, tmp_path):
    path = tmp_path / "-i %03d; $(touch x) ñ.mp4"
    path.write_bytes(scenes_video.read_bytes())
    use_cases = build_use_cases(settings)
    media = use_cases.open_video.execute(str(path))
    folder = use_cases.workspaces.create()
    try:
        stored = use_cases.add_capture.execute(media, 0, folder)
        assert Path(folder.path(stored.file)).stat().st_size > 0
    finally:
        folder.discard()


def test_binaries_must_come_from_absolute_locations(tmp_path, monkeypatch):
    for name in ("ffmpeg", "ffprobe", "ffmpeg.exe", "ffprobe.exe"):
        (tmp_path / name).touch()
    monkeypatch.chdir(tmp_path)
    with pytest.raises(VideoScriptioError):
        locate_binaries(None, None, ".")
    with pytest.raises(VideoScriptioError):  # la carpeta configurada manda aunque el PATH sirva
        locate_binaries(tmp_path / "otra", None, str(tmp_path))
    assert locate_binaries(None, None, str(tmp_path)).ffmpeg.is_absolute()


def test_the_command_is_a_list_and_paths_are_never_options():
    arguments = restricted_input("-y")
    assert arguments[arguments.index("-i") + 1] == "file:-y"
    assert arguments[arguments.index("-protocol_whitelist") + 1] == "file"
