"""El PDF entrega las imágenes como JPEG temporales del trabajo y no las acumula en memoria."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from reportlab.platypus import SimpleDocTemplate

from tests.integration.test_export_pdf_zip import make_case, run
from videoscriptio.application.exports.document import ExportFormat, ExportOptions
from videoscriptio.application.exports.export_document import ExportDocumentUseCase
from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.infrastructure.exporters.pdf import PdfExporter
from videoscriptio.infrastructure.filesystem.output_folder import DestinationFolder
from videoscriptio.infrastructure.filesystem.workspace import JobWorkspace

SCRIPT = Path(__file__).parents[1] / "support" / "pdf_memory.py"
PDF_ONLY = ExportOptions(frozenset({ExportFormat.PDF}))


def jpegs(workspace: JobWorkspace) -> list[str]:
    folder = Path(workspace.path("x.png")).parent
    return sorted(path.name for path in folder.iterdir() if path.suffix != ".png")


def export(case, images=None, cancellation=None):
    workspace, segments, captures, destination = case
    cases = ExportDocumentUseCase({ExportFormat.PDF: PdfExporter()}, DestinationFolder())
    return cases.execute(
        "Clase", segments, captures, PDF_ONLY, str(destination), images or workspace, cancellation
    )


def test_the_images_wait_as_jpeg_files_of_the_job_and_are_removed(tmp_path, monkeypatch):
    case = make_case(tmp_path)
    case[0].write("ajeno.jpg", b"no es del exportador")
    seen: list[list[str]] = []
    original = SimpleDocTemplate.build

    def spy(self, story, **kwargs):
        seen.append(jpegs(case[0]))  # qué hay en la carpeta del trabajo al armar el PDF
        return original(self, story, **kwargs)

    monkeypatch.setattr(SimpleDocTemplate, "build", spy)
    export(case)
    assert seen == [
        ["ajeno.jpg", "pdf-000001.jpg", "pdf-000002.jpg", "pdf-000003.jpg", "propio.lock"]
    ]
    assert jpegs(case[0]) == ["ajeno.jpg", "propio.lock"]  # solo se borra lo propio


def test_a_corrupt_image_leaves_no_temporary(tmp_path):
    case = make_case(tmp_path)
    case[0].write("c000006000.png", b"\x89PNG\r\n\x1a\nroto")
    with pytest.raises(VideoScriptioError):
        export(case)
    assert jpegs(case[0]) == ["propio.lock"]


def test_a_failure_while_building_leaves_no_temporary(tmp_path, monkeypatch):
    case = make_case(tmp_path)

    def broken(self, story, **kwargs):
        raise OSError("disco")

    monkeypatch.setattr(SimpleDocTemplate, "build", broken)
    with pytest.raises(VideoScriptioError):
        export(case)
    assert jpegs(case[0]) == ["propio.lock"]
    assert list(case[3].iterdir()) == []


def test_a_lost_temporary_fails_the_pdf_cleanly(tmp_path, monkeypatch):
    case = make_case(tmp_path)
    original = SimpleDocTemplate.build

    def lose(self, story, **kwargs):
        case[0].remove("pdf-000002.jpg")
        return original(self, story, **kwargs)

    monkeypatch.setattr(SimpleDocTemplate, "build", lose)
    with pytest.raises(VideoScriptioError) as error:
        export(case)
    assert error.value.code is ErrorCode.WORKSPACE_FAILED
    assert jpegs(case[0]) == ["propio.lock"]


def test_cancelling_halfway_leaves_no_temporary(tmp_path):
    case = make_case(tmp_path)
    cancellation = CancellationSource()
    workspace = case[0]

    class CancelsOnSecondImage:
        reads = 0

        def read(self, name):
            self.reads += 1
            if self.reads == 2:
                cancellation.request()
                cancellation.check()
            return workspace.read(name)

        write = staticmethod(workspace.write)
        path = staticmethod(workspace.path)
        remove = staticmethod(workspace.remove)

    with pytest.raises(VideoScriptioError) as error:
        export(case, CancelsOnSecondImage(), cancellation)
    assert error.value.code is ErrorCode.CANCELLED
    assert jpegs(workspace) == ["propio.lock"]


def test_a_temporary_that_cannot_be_removed_does_not_stop_the_others(tmp_path, monkeypatch):
    case = make_case(tmp_path)
    original = JobWorkspace.remove

    def first_is_in_use(self, name):
        if name == "pdf-000001.jpg":
            raise PermissionError(name)
        original(self, name)

    monkeypatch.setattr(JobWorkspace, "remove", first_is_in_use)
    result = export(case)
    assert result.failed == ()  # el PDF ya estaba bien hecho
    assert jpegs(case[0]) == ["pdf-000001.jpg", "propio.lock"]  # se va con la carpeta del trabajo


def test_equal_captures_are_still_embedded_once(tmp_path):
    case = make_case(tmp_path)
    case[0].write("c000006000.png", case[0].read("c000002000.png"))
    result = run(case, {ExportFormat.PDF})
    pdf = (case[3] / result.folder_name / "Clase.pdf").read_bytes()
    assert pdf.count(b"/Subtype /Image") == 2


def test_240_full_hd_captures_stay_under_400_mb(tmp_path):
    done = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path), "240"],
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert done.returncode == 0, done.stderr
    peak, images, _size, failed = (int(value) for value in done.stdout.split())
    assert (images, failed) == (240, 0)
    assert 0 < peak < 400, f"memoria máxima: {peak} MB"
