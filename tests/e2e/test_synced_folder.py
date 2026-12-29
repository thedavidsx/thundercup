"""El aviso de OneDrive en la ventana real: en Destino y antes de exportar, solo si corresponde."""

from __future__ import annotations

from dataclasses import replace

import pytest

from videoscriptio.application.synchronization.process_video import ProcessVideo
from videoscriptio.bootstrap.composition import build_use_cases, build_window
from videoscriptio.domain.options import CaptureMethod

pytestmark = pytest.mark.media


class Silent:
    def record(self, *_args, **_kwargs):
        return None


@pytest.fixture
def window(qtbot, settings, scenes_video, tmp_path):
    isolated = replace(
        settings,
        data_dir=tmp_path / "datos",
        output_dir=tmp_path / "Documentos" / "VideoScriptio",
        synced_folders=(tmp_path / "OneDrive",),
    )
    use_cases = build_use_cases(isolated)
    process = ProcessVideo(use_cases.process_video._extract_captures, None, Silent())
    window = build_window(replace(use_cases, process_video=process), isolated)
    window.ask = lambda *_: True
    qtbot.addWidget(window)
    window.show()
    window.session.open(str(scenes_video))
    qtbot.waitUntil(lambda: window.session.media is not None, timeout=10_000)
    yield window
    window.close()


def test_destination_warns_only_while_the_folder_is_inside_onedrive(window, tmp_path):
    page = window.configure_page
    assert not page.output_warning.isVisibleTo(page)
    window.configure.choose_output(str(tmp_path / "OneDrive" / "Videos"))
    assert page.output_warning.isVisibleTo(page)
    assert "OneDrive" in page.output_warning.text()
    window.configure.choose_output(str(tmp_path / "Videos"))
    assert not page.output_warning.isVisibleTo(page)


def test_changing_the_folder_on_the_export_stage_warns_too(window, qtbot, tmp_path):
    window.configure.update(transcribe=False, method=CaptureMethod.INTERVAL, interval_ms=10_000)
    window.configure_page.start.click()
    qtbot.waitUntil(lambda: window.stages.currentIndex() == 2, timeout=30_000)
    window.review_page.export.click()
    qtbot.waitUntil(lambda: window.export.plan is not None, timeout=10_000)
    assert not any("OneDrive" in note for note in window.export.notices)
    window.export.choose_destination(str(tmp_path / "OneDrive" / "Videos"))
    qtbot.waitUntil(lambda: window.export.plan is not None, timeout=10_000)
    assert any("OneDrive" in note for note in window.export.notices)
    assert window.export.can_export  # avisa, no impide
    assert any(
        "OneDrive" in label.text() for label in window.export_page.note_labels
    )  # y está a la vista
