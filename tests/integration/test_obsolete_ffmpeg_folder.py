"""El paquete, con la variable apuntando a una carpeta que ya no existe: abre, procesa y avisa."""

from __future__ import annotations

from dataclasses import replace

import pytest

from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.bootstrap.composition import build_use_cases, ignored_binaries_notice
from videoscriptio.domain.options import ExtractionOptions

pytestmark = pytest.mark.media


@pytest.fixture
def packaged(settings, binaries, tmp_path):
    """Como el ejecutable: trae su FFmpeg, y la variable quedó apuntando a otra parte."""
    return replace(
        settings,
        data_dir=tmp_path / "datos",
        configured_binaries=tmp_path / "carpeta que ya no existe",
        bundled_binaries=binaries.ffmpeg.parent,
        search_path="",
    )


class Sink(list):
    report = list.append


def test_it_opens_and_processes_with_the_bundled_ffmpeg(packaged, scenes_video):
    use_cases = build_use_cases(packaged)
    media = use_cases.open_video.execute(str(scenes_video))
    folder = use_cases.workspaces.create()
    try:
        result = use_cases.process_video.execute(
            media, ExtractionOptions(transcribe=False), folder, Sink(), CancellationSource()
        )
        assert not result.incidents
        assert result.captures
    finally:
        folder.discard()


def test_it_says_which_folder_it_left_aside_only_once(packaged, tmp_path):
    first = ignored_binaries_notice(build_use_cases(packaged), packaged)
    assert str(packaged.configured_binaries) in first
    assert "VIDEOSCRIPTIO_FFMPEG_DIR" in first
    assert ignored_binaries_notice(build_use_cases(packaged), packaged) == ""
    other = replace(packaged, configured_binaries=tmp_path / "otra que tampoco existe")
    assert str(other.configured_binaries) in ignored_binaries_notice(build_use_cases(other), other)


def test_there_is_nothing_to_say_when_the_folder_serves(packaged, binaries):
    fine = replace(packaged, configured_binaries=binaries.ffmpeg.parent)
    assert ignored_binaries_notice(build_use_cases(fine), fine) == ""
    assert not (fine.data_dir / "preferencias.json").exists()
