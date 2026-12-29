"""S06 y S09."""

import logging
import subprocess
import sys

import pytest

from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.infrastructure.filesystem.atomic import AtomicFileWriter
from videoscriptio.infrastructure.logging.events import log_to_file, record
from videoscriptio.infrastructure.media.process import ProcessRunner


def test_the_log_cannot_carry_text_or_paths(caplog):
    caplog.set_level(logging.INFO, "videoscriptio")
    record("probe_done", job="abc123", code="/home/ana/clave secreta.mp4", elapsed_ms=12)
    record("dijo: hola")
    assert caplog.messages == ["probe_done job=abc123 code=invalid ms=12", "invalid"]


def test_the_event_file_holds_only_opaque_events(tmp_path):
    logger = logging.getLogger("videoscriptio")
    before = logger.level
    handler = log_to_file(tmp_path / "registro" / "videoscriptio.log")
    assert handler is not None
    try:
        record("job_started", job="abc123")
        record("job_ended", job="abc123", code="/home/ana/secreto.mp4", elapsed_ms=40)
        handler.flush()
    finally:
        logger.removeHandler(handler)
        handler.close()
        logger.setLevel(before)
    lines = (tmp_path / "registro" / "videoscriptio.log").read_text("utf8").splitlines()
    assert [line.split(" ", 2)[2] for line in lines] == [
        "job_started job=abc123",
        "job_ended job=abc123 code=invalid ms=40",
    ]
    assert "secreto" not in "".join(lines)


def test_an_unwritable_log_does_not_stop_the_program(tmp_path):
    blocker = tmp_path / "archivo"
    blocker.write_text("no es una carpeta")
    assert log_to_file(blocker / "registro" / "videoscriptio.log") is None


def test_a_dangling_link_is_not_followed_when_writing(tmp_path):
    witness = tmp_path / "fuera.png"
    try:
        (tmp_path / "c.png").symlink_to(witness)
    except OSError as error:  # en Windows hace falta el permiso o el modo desarrollador
        pytest.skip(f"este usuario no puede crear enlaces simbólicos: {error}")
    path = AtomicFileWriter().write_new(str(tmp_path / "c.png"), b"x")
    assert path.endswith("c (2).png")
    assert not witness.exists()


def test_two_writes_with_the_same_name_lose_nothing(tmp_path):
    writer = AtomicFileWriter()
    first = writer.write_new(str(tmp_path / "c.png"), b"uno")
    second = writer.write_new(str(tmp_path / "c.png"), b"dos")
    assert first == str(tmp_path / "c.png")
    assert second == str(tmp_path / "c (2).png")
    assert (tmp_path / "c.png").read_bytes() == b"uno"
    assert (tmp_path / "c (2).png").read_bytes() == b"dos"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["c (2).png", "c.png"]


def test_unwritable_destination_is_reported(tmp_path):
    with pytest.raises(VideoScriptioError) as caught:
        AtomicFileWriter().write_new(str(tmp_path / "no" / "c.png"), b"x")
    assert caught.value.code is ErrorCode.DESTINATION_NOT_WRITABLE


def run_python(code: str, **limits):
    options = {"timeout_s": 20, "max_output": 1_000_000} | limits
    return ProcessRunner().run([sys.executable, "-c", code], **options)


@pytest.mark.media
def test_playback_does_not_print_the_path(scenes_video):
    code = (
        "import sys\n"
        "from PySide6.QtCore import QTimer\n"
        "from PySide6.QtWidgets import QApplication\n"
        "from videoscriptio.bootstrap.main import configure_application\n"
        "from videoscriptio.domain.media import Media\n"
        "from videoscriptio.presentation.components.player import VideoPlayer\n"
        "app = QApplication([]); configure_application(app); player = VideoPlayer()\n"
        "shown = []; player.sink.videoFrameChanged.connect(shown.append)\n"
        "player.load(Media('a', 'v', sys.argv[1], 30000, 320, 240, 0, True))\n"
        "QTimer.singleShot(1500, app.quit); app.exec(); player.unload()\n"
        "print('cuadros', len(shown) > 0)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code, str(scenes_video)], capture_output=True, text=True, timeout=60
    )
    assert "cuadros True" in result.stdout, result.stderr
    assert scenes_video.stem not in result.stdout + result.stderr
    assert str(scenes_video.parent) not in result.stderr


def test_process_limits():
    for code, limits, expected in (
        ("import time; time.sleep(30)", {"timeout_s": 0.3}, ErrorCode.ENGINE_TIMEOUT),
        ("print('x' * 9_000_000)", {"max_output": 1000}, ErrorCode.MEDIA_LIMIT_EXCEEDED),
        ("raise SystemExit(3)", {}, ErrorCode.ENGINE_FAILED),
    ):
        with pytest.raises(VideoScriptioError) as caught:
            run_python(code, **limits)
        assert caught.value.code is expected


def test_the_child_does_not_inherit_the_environment(monkeypatch):
    monkeypatch.setenv("CLAVE_PRIVADA", "secreto")
    monkeypatch.setenv("http_proxy", "http://x")
    output = run_python("import os; print(sorted(os.environ))").stdout
    assert b"CLAVE" not in output
    assert b"proxy" not in output
