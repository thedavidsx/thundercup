"""La variable de FFmpeg que quedó apuntando a ninguna parte no deja sin programa al paquete."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.infrastructure.media.binaries import locate_binaries
from videoscriptio.presentation.viewmodels.messages import message

SUFFIX = ".exe" if sys.platform == "win32" else ""


def with_binaries(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("ffmpeg", "ffprobe"):
        (folder / f"{name}{SUFFIX}").write_bytes(b"x")
    return folder


@pytest.mark.parametrize("configured", ["no-existe", "vacia", "relativa"])
def test_a_configured_folder_that_does_not_serve_gives_way_to_the_bundled_one(tmp_path, configured):
    bundled = with_binaries(tmp_path / "bin")
    (tmp_path / "vacia").mkdir()
    folder = Path("relativa") if configured == "relativa" else tmp_path / configured
    found = locate_binaries(folder, bundled, "")
    assert found.ffmpeg.parent == bundled.resolve()
    assert found.ignored == folder


def test_a_configured_folder_that_serves_wins_over_the_bundled_one(tmp_path):
    own = with_binaries(tmp_path / "propia")
    found = locate_binaries(own, with_binaries(tmp_path / "bin"), "")
    assert found.ffmpeg.parent == own.resolve()
    assert found.ignored is None


@pytest.mark.parametrize("bundled", [None, "vacia"])
def test_without_bundled_binaries_it_still_fails_and_the_path_is_not_searched(tmp_path, bundled):
    on_path = with_binaries(tmp_path / "en el path")
    (tmp_path / "vacia").mkdir()
    with pytest.raises(VideoScriptioError) as failure:
        locate_binaries(
            tmp_path / "no-existe", tmp_path / bundled if bundled else None, str(on_path)
        )
    assert failure.value.code is ErrorCode.ENGINE_FOLDER_INVALID


def test_the_message_names_the_variable():
    assert "VIDEOSCRIPTIO_FFMPEG_DIR" in message(ErrorCode.ENGINE_FOLDER_INVALID)
