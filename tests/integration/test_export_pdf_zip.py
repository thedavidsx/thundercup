"""PDF y ZIP con los adaptadores reales sobre una carpeta de prueba."""

from __future__ import annotations

import hashlib
import io
import re
import zipfile
from pathlib import Path

import cv2
import numpy as np
import pytest

from tests.support.pdf_text import _objects, page_texts, positioned_lines
from videoscriptio.application.exports.document import ExportFormat, ExportOptions, WarningKind
from videoscriptio.application.exports.export_document import (
    ExportDocumentUseCase,
    ExportFailedError,
)
from videoscriptio.domain.captures import Capture, CaptureOrigin
from videoscriptio.domain.errors import ErrorCode
from videoscriptio.domain.segments import Segment
from videoscriptio.infrastructure.exporters.archive import ZipExporter
from videoscriptio.infrastructure.exporters.images import PngExporter
from videoscriptio.infrastructure.exporters.markdown import MarkdownExporter
from videoscriptio.infrastructure.exporters.pdf import PdfExporter
from videoscriptio.infrastructure.exporters.text import SrtExporter, TxtExporter
from videoscriptio.infrastructure.filesystem.output_folder import DestinationFolder
from videoscriptio.infrastructure.filesystem.workspace import WorkspaceRoot

HOSTILE = "<b>negrita</b> &amp; <font color='red'>x</font> ![x](http://malo/p.png)"
SPANISH = "Canción de la mañana: él pidió más años, ¿y qué? ¡Qué lástima!"


def png(seed: int, width: int = 1600, height: int = 900) -> bytes:
    rng = np.random.default_rng(seed)
    image = rng.integers(0, 255, (height, width, 3), dtype=np.uint8)
    done, data = cv2.imencode(".png", image)
    assert done
    return bytes(data)


def make_case(tmp_path: Path, texts=(SPANISH, HOSTILE), instants=(2_000, 6_000, 9_500)):
    workspace = WorkspaceRoot(tmp_path / "trabajos").create()
    segments = (Segment("s1", 1_000, 5_000, texts[0]), Segment("s2", 8_000, 12_000, texts[1]))
    captures = []
    for number, instant in enumerate(instants):
        name = f"c{instant:09d}.png"
        workspace.write(name, png(number, 320, 180))
        captures.append(Capture(name[:-4], instant, name, CaptureOrigin.MANUAL))
    destination = tmp_path / "salida"
    destination.mkdir(exist_ok=True)
    return workspace, segments, captures, destination


def use_case() -> ExportDocumentUseCase:
    return ExportDocumentUseCase(
        {
            ExportFormat.TXT: TxtExporter(),
            ExportFormat.SRT: SrtExporter(),
            ExportFormat.MARKDOWN: MarkdownExporter(),
            ExportFormat.PNG: PngExporter(),
            ExportFormat.PDF: PdfExporter(),
            ExportFormat.ZIP: ZipExporter(),
        },
        DestinationFolder(),
    )


def run(case, formats, title="Clase", show_times=True, destination=None):
    workspace, segments, captures, folder = case
    options = ExportOptions(frozenset(formats), show_times)
    return use_case().execute(
        title, segments, captures, options, str(destination or folder), workspace
    )


def pdf_pages(path: Path) -> list[str]:
    data = path.read_bytes()
    assert data.startswith(b"%PDF-") and data.rstrip().endswith(b"%%EOF")
    return page_texts(data)


def pdf_images(path: Path) -> int:
    return path.read_bytes().count(b"/Subtype /Image")


def test_the_zip_has_exactly_the_selection(tmp_path):
    case = make_case(tmp_path)
    result = run(case, {ExportFormat.TXT, ExportFormat.PNG, ExportFormat.PDF, ExportFormat.ZIP})
    folder = case[3] / result.folder_name
    with zipfile.ZipFile(folder / "Clase.zip") as archive:
        names = archive.namelist()
        assert archive.testzip() is None
    assert names == [
        "Clase.pdf",
        "Clase.txt",
        "imagenes/001_00-02.png",
        "imagenes/002_00-06.png",
        "imagenes/003_00-09.png",
    ]
    assert "Clase.zip" not in names
    assert not any(name.startswith(("/", "..")) or ":" in name or "\\" in name for name in names)


def test_the_zip_leaves_out_discarded_images_and_what_is_not_in_the_selection(tmp_path):
    workspace, segments, captures, destination = make_case(tmp_path)
    captures[1] = Capture(
        captures[1].id, captures[1].time_ms, captures[1].file, CaptureOrigin.MANUAL, included=False
    )
    workspace.write("video-secreto.mp4", b"video")  # vive en el área de trabajo, no se exporta
    case = (workspace, segments, captures, destination)
    result = run(case, {ExportFormat.MARKDOWN, ExportFormat.PNG, ExportFormat.ZIP})
    with zipfile.ZipFile(destination / result.folder_name / "Clase.zip") as archive:
        names = archive.namelist()
        content = b"".join(archive.read(name) for name in names)
    assert names == ["Clase.md", "imagenes/001_00-02.png", "imagenes/002_00-09.png"]
    assert b"video-secreto" not in content
    assert sorted(entry.path for entry in result.manifest) == sorted([*names, "Clase.zip"])


def test_the_zip_follows_the_formats_that_were_really_published(tmp_path):
    case = make_case(tmp_path)

    class Failing:
        format = ExportFormat.TXT

        def export(self, document, images, staged):
            staged.write("Clase.txt", b"a medias")
            raise OSError

    cases = ExportDocumentUseCase(
        {
            ExportFormat.TXT: Failing(),
            ExportFormat.MARKDOWN: MarkdownExporter(),
            ExportFormat.ZIP: ZipExporter(),
        },
        DestinationFolder(),
    )
    options = ExportOptions(frozenset({ExportFormat.TXT, ExportFormat.MARKDOWN, ExportFormat.ZIP}))
    result = cases.execute("Clase", case[1], case[2], options, str(case[3]), case[0])
    with zipfile.ZipFile(case[3] / result.folder_name / "Clase.zip") as archive:
        assert archive.namelist() == ["Clase.md"]
    assert [failure.format for failure in result.failed] == [ExportFormat.TXT]


def test_a_zip_alone_has_nothing_to_pack_and_leaves_nothing(tmp_path):
    case = make_case(tmp_path)
    with pytest.raises(ExportFailedError) as raised:
        run(case, {ExportFormat.ZIP})
    assert raised.value.code is ErrorCode.EXPORT_EMPTY
    assert list(case[3].iterdir()) == []


def test_two_zips_of_the_same_selection_are_identical_byte_for_byte(tmp_path):
    formats = {ExportFormat.TXT, ExportFormat.MARKDOWN, ExportFormat.PNG, ExportFormat.PDF}
    formats.add(ExportFormat.ZIP)
    first_case = make_case(tmp_path / "uno")
    second_case = make_case(tmp_path / "dos")
    first = run(first_case, formats)
    second = run(second_case, formats)
    one = (first_case[3] / first.folder_name / "Clase.zip").read_bytes()
    two = (second_case[3] / second.folder_name / "Clase.zip").read_bytes()
    assert hashlib.sha256(one).digest() == hashlib.sha256(two).digest()
    assert one == two
    with zipfile.ZipFile(io.BytesIO(one)) as archive:
        assert {info.date_time for info in archive.infolist()} == {(1980, 1, 1, 0, 0, 0)}


def test_the_pdf_opens_and_extracts_accents_and_enye_with_its_images(tmp_path):
    case = make_case(tmp_path)
    result = run(case, {ExportFormat.PDF})
    path = case[3] / result.folder_name / "Clase.pdf"
    assert result.warnings == ()
    texts = pdf_pages(path)
    full = " ".join(texts)
    for word in ("Canción", "mañana", "él", "pidió", "más", "años", "¿y qué?", "¡Qué lástima!"):
        assert word in full
    assert "Página 1" in full
    lines = [line for text in texts for line in text.splitlines()]
    # En el orden del documento: primero el tiempo y luego su texto.
    assert lines.index("00:01") + 1 == next(i for i, line in enumerate(lines) if "Canción" in line)
    assert lines.index("00:08") + 1 == next(i for i, line in enumerate(lines) if "negrita" in line)
    assert pdf_images(path) == 3
    # sin PNG pedido no aparece la carpeta de imágenes: el PDF las lleva dentro
    assert [entry.path for entry in result.manifest] == ["Clase.pdf"]


def test_the_pdf_shows_hostile_text_as_text_and_respects_times_off(tmp_path):
    case = make_case(tmp_path)
    result = run(case, {ExportFormat.PDF}, show_times=False)
    texts = pdf_pages(case[3] / result.folder_name / "Clase.pdf")
    full = " ".join(texts)
    assert "<b>negrita</b>" in full
    assert "&amp;" in full
    assert "<font color='red'>x</font>" in full
    assert not re.search(r"\d\d:\d\d", full)  # ningún tiempo, tampoco bajo las imágenes
    data = (case[3] / result.folder_name / "Clase.pdf").read_bytes()
    body = [(x, line) for x, line in positioned_lines(data) if not line.startswith("Página")]
    assert {x for x, _ in body} == {body[0][0]}  # sin columna de tiempo: todo al mismo margen


def test_each_pdf_image_carries_its_time_when_times_are_on(tmp_path):
    case = make_case(tmp_path)
    result = run(case, {ExportFormat.PDF})
    texts = pdf_pages(case[3] / result.folder_name / "Clase.pdf")
    lines = [line for text in texts for line in text.splitlines()]
    assert [line for line in lines if line in ("00:02", "00:06", "00:09")] == [
        "00:02",
        "00:06",
        "00:09",
    ]


def test_the_pdf_reduces_big_images(tmp_path):
    case = make_case(tmp_path)
    case[0].write("c000002000.png", png(7, 3840, 2160))
    result = run(case, {ExportFormat.PDF})
    original = len(case[0].read("c000002000.png"))
    pdf = (case[3] / result.folder_name / "Clase.pdf").read_bytes()
    assert len(pdf) < original / 4
    assert b"/Width 1280" in pdf


def test_the_pdf_warns_about_characters_without_a_glyph_and_keeps_going(tmp_path):
    case = make_case(tmp_path, texts=("Hola 漢字 mundo 😀", "Segundo"))
    result = run(case, {ExportFormat.PDF})
    assert [(w.format, w.kind) for w in result.warnings] == [
        (ExportFormat.PDF, WarningKind.MISSING_GLYPHS)
    ]
    assert set(result.warnings[0].detail) == {"漢", "字", "😀"}
    texts = pdf_pages(case[3] / result.folder_name / "Clase.pdf")
    assert "Hola ?? mundo ?" in " ".join(texts)


def test_a_gallery_without_text_has_no_invented_text(tmp_path):
    case = make_case(tmp_path, texts=("   ", "​"))
    result = run(case, {ExportFormat.PDF}, title="Galería", show_times=False)
    path = case[3] / result.folder_name / "Galería.pdf"
    texts = pdf_pages(path)
    lines = [line for text in texts for line in text.splitlines()]
    assert [line for line in lines if not line.startswith("Página ")] == ["Galería"]
    assert len(lines) == 1 + len(texts)  # el título y un número por página, nada más
    assert pdf_images(path) == 3


def test_a_gallery_with_times_on_only_adds_the_times_of_its_images(tmp_path):
    case = make_case(tmp_path, texts=("   ", "​"))
    result = run(case, {ExportFormat.PDF}, title="Galería")
    texts = pdf_pages(case[3] / result.folder_name / "Galería.pdf")
    lines = [line for text in texts for line in text.splitlines()]
    assert [line for line in lines if not line.startswith("Página ")] == [
        "Galería",
        "00:02",
        "00:06",
        "00:09",
    ]


def test_the_pdf_puts_each_time_in_its_own_column_and_the_text_on_the_right(tmp_path):
    case = make_case(tmp_path, texts=(" ".join(["largo"] * 60), "corto"))
    result = run(case, {ExportFormat.PDF})
    data = (case[3] / result.folder_name / "Clase.pdf").read_bytes()
    lines = [(x, t) for x, t in positioned_lines(data) if not t.startswith("Página")]
    times = [(x, t) for x, t in lines if re.fullmatch(r"\d\d:\d\d", t)]
    assert [t for _, t in times] == ["00:01", "00:02", "00:06", "00:08", "00:09"]
    assert len({x for x, _ in times}) == 2  # la del tiempo del texto y la de los de las imágenes
    margin = min(x for x, _ in lines)
    assert times[0][0] == margin  # el tiempo del segmento, en la columna izquierda, en azul
    text_x = {x for x, t in lines if t.startswith("largo") or t == "corto"}
    assert len(text_x) == 1 and text_x.pop() > margin  # todas las líneas del texto, alineadas
    assert {x for x, t in times if t in ("00:02", "00:06", "00:09")} == {
        x for x, t in lines if t == "corto"
    }  # las imágenes y su tiempo, en la columna del texto
    assert b".113725 .305882 .847059 rg" in _flate_all(data)  # azul de la interfaz


def _flate_all(data: bytes) -> bytes:
    return b"\n".join(raw for _head, raw in _objects(data).values())


def test_a_segment_that_crosses_a_page_keeps_its_column_and_its_order(tmp_path):
    words = [f"palabra{n:04d}" for n in range(1500)]
    case = make_case(tmp_path, texts=(" ".join(words), "final"), instants=(2_000, 9_500))
    result = run(case, {ExportFormat.PDF})
    data = (case[3] / result.folder_name / "Clase.pdf").read_bytes()
    assert len(page_texts(data)) >= 3
    lines = [(x, t) for x, t in positioned_lines(data) if not t.startswith("Página")]
    body = [(x, t) for x, t in lines if t.startswith("palabra")]
    assert len({x for x, _ in body}) == 1  # también en la página siguiente
    assert " ".join(t for _, t in body).split() == words  # ninguna palabra falta ni se repite
    texts = [t for _, t in lines]
    assert texts.count("00:01") == 1  # el tiempo no se repite al pasar de página
    assert texts.index("00:01") < texts.index(body[0][1])
    order = [texts.index(mark) for mark in ("00:01", "00:02", "00:08", "00:09")]
    assert order == sorted(order) and texts.index("final") == order[2] + 1


def test_an_hour_long_video_shows_hours_in_the_whole_pdf(tmp_path):
    case = make_case(tmp_path)
    workspace, segments, captures, folder = case
    options = ExportOptions(frozenset({ExportFormat.PDF}), True)
    result = use_case().execute(
        "Clase", segments, captures, options, str(folder), workspace, duration_ms=3_700_000
    )
    lines = [
        t
        for text in pdf_pages(folder / result.folder_name / "Clase.pdf")
        for t in text.splitlines()
    ]
    assert {"00:00:01", "00:00:02", "00:00:08", "00:00:09"} <= set(lines)
    assert not any(re.fullmatch(r"\d\d:\d\d", line) for line in lines)


def test_a_document_without_images_is_still_a_good_pdf(tmp_path):
    workspace, segments, _, destination = make_case(tmp_path)
    case = (workspace, segments, [], destination)
    result = run(case, {ExportFormat.PDF, ExportFormat.ZIP})
    path = destination / result.folder_name / "Clase.pdf"
    texts = pdf_pages(path)
    assert "Canción" in " ".join(texts)
    assert pdf_images(path) == 0


def test_a_long_document_gets_a_page_number_on_each_page(tmp_path):
    long_text = " ".join(["palabra"] * 4000)
    case = make_case(tmp_path, texts=(long_text, "fin"))
    result = run(case, {ExportFormat.PDF})
    texts = pdf_pages(case[3] / result.folder_name / "Clase.pdf")
    assert len(texts) >= 3
    for number, text in enumerate(texts, 1):
        assert f"Página {number}" in text


def test_what_the_preview_lists_is_what_the_export_writes(tmp_path):
    """La vista previa de T08 sale de los mismos nombres que usan los exportadores."""
    from videoscriptio.application.exports.preview import summarize

    case = make_case(tmp_path)
    _, segments, captures, _ = case
    formats = frozenset(ExportFormat)
    planned = {item.path for item in summarize("Clase", segments, captures).items(formats)}
    result = run(case, formats)
    paths = [entry.path for entry in result.manifest]
    assert planned == {path.split("/")[0] + ("/" if "/" in path else "") for path in paths}


def test_a_corrupt_image_fails_the_pdf_without_leaving_it_published(tmp_path):
    case = make_case(tmp_path)
    case[0].write("c000002000.png", b"\x89PNG\r\n\x1a\nroto")
    result = run(case, {ExportFormat.PDF, ExportFormat.TXT})
    assert [failure.format for failure in result.failed] == [ExportFormat.PDF]
    assert result.failed[0].code is ErrorCode.EXPORT_INVALID
    assert [entry.path for entry in result.manifest] == ["Clase.txt"]
