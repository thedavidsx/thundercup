"""T08: la etapa Exportar con la ventana real, FFmpeg real y archivos reales.

La prueba de punta a punta usa el motor de voz real con el modelo en miniatura de
`tests/support`: prueba la integración, no la calidad del reconocimiento.
"""

from __future__ import annotations

import hashlib
import logging
import threading
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication

from tests.support.pdf_text import page_texts
from tests.support.synthetic_model import PHRASE, build
from videoscriptio.application.exports.document import ExportFormat as F
from videoscriptio.application.ports.transcription import InstalledModel
from videoscriptio.application.synchronization.process_video import ProcessVideo
from videoscriptio.bootstrap.composition import build_use_cases, build_window
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.options import CaptureMethod
from videoscriptio.domain.segments import RawSegment
from videoscriptio.infrastructure.logging.events import log_to_file
from videoscriptio.presentation.viewmodels.export import ExportState

pytestmark = pytest.mark.media
VOICE = Path(__file__).parents[1] / "resources" / "voz.ogg"
CORRECTED = "Frase corregida: ñandú"
LINES = [
    RawSegment(0, 9000, "Primera escena"),
    RawSegment(10_000, 14_000, "Segunda escena con más texto"),
    RawSegment(20_000, 28_000, "Tercera"),
]


class Silent:
    def record(self, *_args, **_kwargs):
        return None


class ScriptedVoice:
    def execute(self, media, options, workspace, sink, cancellation, collect):
        for line in LINES:
            collect(line)
        return "es"


@pytest.fixture
def isolated(settings, tmp_path):
    """Datos propios y un destino que todavía no existe, como en un equipo nuevo."""
    return replace(
        settings, data_dir=tmp_path / "datos", output_dir=tmp_path / "Documentos" / "VideoScriptio"
    )


def open_window(qtbot, settings, video, use_cases):
    window = build_window(use_cases, settings)
    window.ask = lambda *_: True
    qtbot.addWidget(window)
    window.show()
    window.session.open(str(video))
    qtbot.waitUntil(lambda: window.session.media is not None, timeout=10_000)
    return window


def close(window, qtbot):
    window.ask = lambda *_: True
    window.close()
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=10_000)


@pytest.fixture
def window(qtbot, isolated, scenes_video):
    """Voz con guion fijo: rápido, para probar la pantalla."""
    use_cases = build_use_cases(isolated)
    original = use_cases.process_video
    process = ProcessVideo(original._extract_captures, ScriptedVoice(), Silent())
    window = open_window(qtbot, isolated, scenes_video, replace(use_cases, process_video=process))
    window.configure.model._installed = InstalledModel("doble", "/m")
    yield window
    close(window, qtbot)


def process(window, qtbot, **options):
    options = {"method": CaptureMethod.INTERVAL, "interval_ms": 5000} | options
    window.configure.update(**options)
    window.configure_page.start.click()
    qtbot.waitUntil(lambda: window.stages.currentIndex() == 2, timeout=30_000)
    return window.review_page


def go_export(window, qtbot):
    window.review_page.export.click()
    assert window.stages.currentIndex() == 3
    qtbot.waitUntil(lambda: window.export.plan is not None, timeout=5000)
    return window.export_page


def export_and_wait(window, qtbot, state=ExportState.DONE):
    window.export_page.start.click()
    qtbot.waitUntil(lambda: window.export.state is state, timeout=60_000)


def exported(window) -> Path:
    return Path(window.export.result.folder)


def zip_hashes(path: Path) -> dict[str, str]:
    with zipfile.ZipFile(path) as archive:
        return {name: hashlib.sha256(archive.read(name)).hexdigest() for name in archive.namelist()}


# --- el flujo completo: criterio principal


@pytest.fixture(scope="module")
def model(tmp_path_factory):
    return build(tmp_path_factory.mktemp("modelo") / "mini")


@pytest.fixture(scope="module")
def spoken_video(make_video):
    """Imagen que cambia en cada cuadro (cada captura es distinta) y voz desde el segundo 3."""
    return make_video(
        "voz con imagen.mkv", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=10:duration=20",
        "-itsoffset", "3", "-i", str(VOICE), "-c:v", "libx264", "-c:a", "copy",
    )  # fmt: skip


def test_end_to_end_import_process_correct_exclude_add_and_export_everything(
    qtbot, isolated, spoken_video, model, tmp_path, monkeypatch
):
    use_cases = build_use_cases(isolated)
    use_cases.speech_model.use_folder(str(model))
    log = tmp_path / "registro" / "videoscriptio.log"
    handler = log_to_file(log)
    window = open_window(qtbot, isolated, spoken_video, use_cases)
    try:
        window.configure.model._installed = use_cases.speech_model.installed()
        assert not isolated.output_dir.exists()  # primera vez: nada creado a mano
        # importar y procesar con el motor real
        window.configure.update(
            transcribe=True, captures=True, method=CaptureMethod.INTERVAL, interval_ms=5000
        )
        window.configure_page.start.click()
        qtbot.waitUntil(lambda: window.stages.currentIndex() == 2, timeout=120_000)
        review = window.review
        segments = review.review.segments
        assert segments and segments[0].text == PHRASE
        assert [c.time_ms for c in review.review.captures] == [0, 5000, 10_000, 15_000]
        # corregir una frase, excluir una captura y agregar otra a mano
        review.edit(segments[0].id, CORRECTED)
        review.include("c000005000", False)
        window.player.seek(12_345)
        qtbot.waitUntil(lambda: window.review.position_ms == 12_345, timeout=5000)
        window.review_page.capture.click()
        qtbot.waitUntil(lambda: len(review.review.captures) == 5, timeout=10_000)
        excluded_png = window.processing.workspace.read("c000005000.png")
        assert window.session.has_unsaved_changes
        # exportar todo con Ctrl+E
        window.activateWindow()
        window.review_page.setFocus()
        qtbot.keyClick(window.review_page, Qt.Key.Key_E, Qt.KeyboardModifier.ControlModifier)
        assert window.stages.currentIndex() == 3
        qtbot.waitUntil(lambda: window.export.plan is not None, timeout=5000)
        page = window.export_page
        assert page.counts.text().endswith("· 4 capturas")
        for fmt in (F.TXT, F.SRT):
            page.rows[fmt].check.click()
        assert window.export.selected == set(F)
        assert "no existe" in " ".join(window.export.notices)  # se avisa que se creará
        export_and_wait(window, qtbot)
        folder = exported(window)
        assert folder.parent == isolated.output_dir and folder.name == "voz con imagen"
        assert not window.session.has_unsaved_changes  # exportar bien marca como guardado

        names = sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*"))
        images = [name for name in names if name.startswith("imagenes/") and name.endswith(".png")]
        assert images == [
            "imagenes/001_00-00.png",
            "imagenes/002_00-10.png",
            "imagenes/003_00-12.png",
            "imagenes/004_00-15.png",
        ]  # ninguna de 00-05: la excluida no sale
        assert all(
            (folder / n).is_file()
            for n in ("voz con imagen.pdf", "voz con imagen.md", "voz con imagen.txt")
        )
        # la captura excluida no aparece en el PDF, en imagenes/ ni en el ZIP
        excluded_hash = hashlib.sha256(excluded_png).hexdigest()
        on_disk = {hashlib.sha256((folder / n).read_bytes()).hexdigest() for n in images}
        in_zip = zip_hashes(folder / "voz con imagen.zip")
        assert excluded_hash not in on_disk and excluded_hash not in in_zip.values()
        assert sorted(n for n in in_zip if n.startswith("imagenes/")) == images
        pdf = (folder / "voz con imagen.pdf").read_bytes()
        assert pdf.count(b"/Subtype /Image") == 4
        text_of_pdf = " ".join(page_texts(pdf))
        shown = text_of_pdf.split()
        for marker in ("00:00", "00:10", "00:12", "00:15"):
            assert marker in shown  # el tiempo bajo cada imagen incluida, sin corchetes
        assert "[00:" not in text_of_pdf
        # la frase corregida sí, y la original ya no en ese lugar
        texts = {
            "pdf": text_of_pdf,
            "txt": (folder / "voz con imagen.txt").read_text("utf-8"),
            "srt": (folder / "voz con imagen.srt").read_text("utf-8"),
            "md": (folder / "voz con imagen.md").read_text("utf-8"),
        }
        for kind, text in texts.items():
            assert CORRECTED in text, kind
            assert text.count(PHRASE) == len(segments) - 1, kind
        # el ZIP trae exactamente lo mismo que la carpeta
        assert {n: hashlib.sha256((folder / n).read_bytes()).hexdigest() for n in in_zip} == in_zip
        # nada con rutas personales en los archivos ni texto del diálogo en el registro
        private = [
            str(tmp_path), tmp_path.as_posix(), str(tmp_path.parent), str(isolated.data_dir),
            window.processing.workspace.id, str(spoken_video),
        ]  # fmt: skip
        # Los flujos del PDF van comprimidos: se revisa también el texto que se extrae de él.
        blobs = [text_of_pdf.encode("utf-8")]
        blobs += [path.read_bytes() for path in folder.rglob("*") if path.is_file()]
        with zipfile.ZipFile(folder / "voz con imagen.zip") as archive:
            blobs += [archive.read(name) for name in in_zip]
        for secret in private:
            assert not any(secret.encode("utf-8") in blob for blob in blobs), secret
        handler.flush()
        events = log.read_text("utf-8")
        assert "export_started" in events and "export_ended" in events and "code=ok" in events
        for secret in (CORRECTED, PHRASE, "Frase", str(tmp_path), tmp_path.as_posix(), "voz con"):
            assert secret not in events
        assert "ñandú" not in events
        # Abrir carpeta y Nuevo video
        opened = []
        monkeypatch.setattr(QDesktopServices, "openUrl", staticmethod(opened.append))
        page.open_folder.click()
        assert opened and Path(opened[0].toLocalFile()) == folder
        page.new_video.click()
        assert window.stages.currentIndex() == 0
    finally:
        if handler is not None:
            logging.getLogger("videoscriptio").removeHandler(handler)
            handler.close()
        close(window, qtbot)


# --- la pantalla


@pytest.mark.parametrize(
    ("options", "offered", "hidden"),
    [
        ({"captures": False}, {F.PDF, F.MARKDOWN, F.TXT, F.SRT}, {F.PNG}),
        ({"transcribe": False}, {F.PDF, F.PNG}, {F.MARKDOWN, F.TXT, F.SRT}),
        ({}, {F.PDF, F.MARKDOWN, F.TXT, F.SRT, F.PNG}, set()),
    ],
    ids=["solo texto", "solo imágenes", "ambas"],
)
def test_the_three_combinations_export_and_offer_no_empty_formats(
    window, qtbot, options, offered, hidden
):
    process(window, qtbot, **options)
    page = go_export(window, qtbot)
    for fmt in hidden:
        row = page.rows[fmt]
        assert not row.check.isEnabled() and not row.check.isChecked()
        assert row.description.text() in (
            "No hay texto para guardar.",
            "No hay imágenes incluidas.",
        )
    for fmt in offered:
        if not page.rows[fmt].check.isChecked():
            page.rows[fmt].check.click()
    assert window.export.selected == offered | {F.ZIP}
    export_and_wait(window, qtbot)
    folder = exported(window)
    assert not window.export.result.failed
    files = [path for path in folder.rglob("*") if path.is_file()]
    assert files and all(path.stat().st_size > 0 for path in files)
    suffixes = {path.suffix for path in files if path.parent == folder}
    expected = {F.PDF: ".pdf", F.MARKDOWN: ".md", F.TXT: ".txt", F.SRT: ".srt", F.ZIP: ".zip"}
    assert suffixes == {suffix for fmt, suffix in expected.items() if fmt in offered | {F.ZIP}}
    assert (folder / "imagenes").is_dir() is (F.PNG in offered)


def test_a_zip_alone_is_not_offered_as_the_only_choice(window, qtbot):
    process(window, qtbot)
    page = go_export(window, qtbot)
    for fmt in (F.PDF, F.MARKDOWN, F.PNG):
        page.rows[fmt].check.click()
    assert not window.export.selected and not page.start.isEnabled()
    zip_row = page.rows[F.ZIP]
    assert not zip_row.check.isEnabled() and not zip_row.check.isChecked()
    assert "al menos un formato" in zip_row.description.text()


def test_before_writing_it_shows_the_folder_conflicts_and_what_will_be_saved(window, qtbot):
    process(window, qtbot)
    destination = Path(window.export.destination)
    (destination / "tres escenas ñandú").mkdir(parents=True)  # ya hay una con ese nombre
    page = go_export(window, qtbot)
    assert page.destination.text() == str(destination / "tres escenas ñandú (2)")
    notes = [note.text() for note in page.note_labels]
    assert any("Ya existe «tres escenas ñandú»" in note and "(2)" in note for note in notes)
    lines = page.items.text().splitlines()
    assert lines[0] == "tres escenas ñandú.pdf"
    assert "imagenes/  ·  6 imágenes PNG" in lines
    assert lines[-1].startswith("tres escenas ñandú.zip")
    assert list(destination.iterdir()) == [destination / "tres escenas ñandú"]  # nada escrito aún


def test_markdown_without_png_is_announced_before_exporting(window, qtbot):
    process(window, qtbot)
    page = go_export(window, qtbot)
    assert not any("Markdown sin PNG" in note.text() for note in page.note_labels)
    page.rows[F.PNG].check.click()
    notes = [note.text() for note in page.note_labels]
    assert any("Markdown sin PNG" in note and "sin imágenes" in note for note in notes)
    assert "sin imágenes" in page.rows[F.MARKDOWN].description.text()
    page.rows[F.PNG].check.click()
    assert not any("Markdown sin PNG" in note.text() for note in page.note_labels)
    page.rows[F.PNG].check.click()
    page.rows[F.MARKDOWN].check.click()  # sin Markdown no hay de qué avisar
    assert not any("Markdown sin PNG" in note.text() for note in page.note_labels)


def test_glyph_warnings_of_the_pdf_are_shown_after_exporting(window, qtbot):
    process(window, qtbot)
    window.review.edit(window.review.review.segments[0].id, "Hola 漢字 mundo")
    page = go_export(window, qtbot)
    export_and_wait(window, qtbot)
    shown = page.result_text.text()
    assert "reemplazó por «?»" in shown and "漢" in shown and "字" in shown
    assert window.export.result.warnings[0].format is F.PDF


def test_a_partial_failure_says_what_was_saved_and_a_retry_does_not_touch_it(window, qtbot):
    process(window, qtbot)
    window.review.edit("s000001", "texto corregido")
    assert window.session.has_unsaved_changes
    exporters = window.export._export._exporters
    working = exporters[F.TXT]

    class Broken:
        format = F.TXT

        def export(self, *_args):
            raise VideoScriptioError(ErrorCode.NO_SPACE)

    exporters[F.TXT] = Broken()
    page = go_export(window, qtbot)
    page.rows[F.TXT].check.click()
    export_and_wait(window, qtbot, ExportState.PARTIAL)
    first = exported(window)
    shown = page.result_text.text()
    assert "Se guardó en «tres escenas ñandú»" in shown and "PDF" in shown
    assert "No se pudo guardar TXT: No hay espacio suficiente" in shown
    assert page.retry.isVisible() and page.open_folder.isVisible()
    # Faltó el TXT, pero el texto quedó en el PDF y las imágenes salieron: nada se perdería (D24).
    assert not window.session.has_unsaved_changes
    assert not (first / "tres escenas ñandú.txt").exists()
    before = sorted(path.name for path in first.iterdir())
    exporters[F.TXT] = working
    page.retry.click()
    qtbot.waitUntil(lambda: window.export.state is ExportState.DONE, timeout=60_000)
    second = exported(window)
    assert second.name == "tres escenas ñandú (2)" and (second / "tres escenas ñandú.txt").is_file()
    assert sorted(path.name for path in first.iterdir()) == before  # lo primero queda intacto
    assert not window.session.has_unsaved_changes


def test_when_nothing_can_be_saved_it_says_so_and_offers_a_retry(window, qtbot):
    process(window, qtbot)
    window.review.edit("s000001", "texto corregido")
    page = go_export(window, qtbot)
    blocker = Path(window.export.destination)
    blocker.parent.mkdir(parents=True, exist_ok=True)
    blocker.write_text("un archivo ocupa el lugar de la carpeta")
    export_and_wait(window, qtbot, ExportState.FAILED)
    assert "No se guardó nada" in page.result_text.text()
    assert page.retry.isVisible() and not page.open_folder.isVisible()
    assert window.session.has_unsaved_changes
    blocker.unlink()
    page.retry.click()
    qtbot.waitUntil(lambda: window.export.state is ExportState.DONE, timeout=60_000)
    assert exported(window).is_dir()


class Slow:
    """Un exportador de PNG que espera a que la prueba lo suelte."""

    format = F.PNG

    def __init__(self, inner):
        self.inner = inner
        self.entered, self.release = threading.Event(), threading.Event()

    def export(self, document, images, staged):
        self.entered.set()
        self.release.wait(20)
        return self.inner.export(document, images, staged)


def test_cancelling_keeps_the_interface_alive_and_saves_nothing(window, qtbot):
    process(window, qtbot)
    slow = Slow(window.export._export._exporters[F.PNG])
    window.export._export._exporters[F.PNG] = slow
    page = go_export(window, qtbot)
    destination = Path(window.export.destination)
    page.start.click()
    assert slow.entered.wait(20)
    assert window.export.state is ExportState.EXPORTING
    assert page.progress.isVisible() and page.cancel.isEnabled() and not page.start.isVisible()
    assert window.reachable() == {3}  # lo exportado es una copia congelada: nada cambia
    page.cancel.click()
    assert window.export.state is ExportState.CANCELLING
    slow.release.set()
    qtbot.waitUntil(lambda: window.export.state is ExportState.IDLE, timeout=20_000)
    assert window.export.cancelled and "Exportación cancelada" in page.result_heading.text()
    # Ni carpeta final ni temporales; y el destino, que se había creado para esto, se deshace.
    assert not destination.exists()
    assert page.start.isVisible() and page.start.isEnabled()


def test_closing_during_an_export_asks_and_cancels_it(window, qtbot):
    process(window, qtbot)
    window.review.edit("s000001", "cambio sin exportar")
    slow = Slow(window.export._export._exporters[F.PNG])
    window.export._export._exporters[F.PNG] = slow
    page = go_export(window, qtbot)
    destination = Path(window.export.destination)
    page.start.click()
    assert slow.entered.wait(20)
    window.ask = lambda *_: False
    window.close()
    assert window.isVisible() and window.export.running
    window.ask = lambda *_: True
    window.close()
    slow.release.set()
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=20_000)
    assert not destination.exists() or list(destination.iterdir()) == []


def test_changes_after_exporting_count_as_unsaved_again(window, qtbot):
    process(window, qtbot)
    go_export(window, qtbot)
    export_and_wait(window, qtbot)
    assert not window.session.has_unsaved_changes
    window.export_page.back.click()
    assert window.stages.currentIndex() == 2
    window.review.edit("s000001", "otra corrección")
    assert window.session.has_unsaved_changes
    page = go_export(window, qtbot)
    assert page.start.isVisible() and not page.result.isVisible()  # pantalla nueva, no el resultado


def test_choosing_another_folder_updates_the_preview_and_is_remembered(window, qtbot, tmp_path):
    process(window, qtbot)
    page = go_export(window, qtbot)
    other = tmp_path / "otra carpeta"
    other.mkdir()
    window.export.choose_destination("")  # cancelar el selector no cambia nada
    assert window.configure.output_dir != other
    window.export.choose_destination(str(other))
    qtbot.waitUntil(lambda: page.destination.text().startswith(str(other)), timeout=5000)
    assert window.configure.output_dir == other
    assert page.destination.text() == str(other / "tres escenas ñandú")
    assert not any("no existe" in note.text() for note in page.note_labels)


def test_an_unusable_destination_is_explained_before_exporting(window, qtbot):
    process(window, qtbot)
    page = go_export(window, qtbot)
    window.configure.output_dir = Path("carpeta relativa")
    window.export.refresh()
    qtbot.waitUntil(lambda: bool(window.export.plan_error), timeout=5000)
    assert "No se pudo guardar ahí" in page.destination.text()
    assert not page.start.isEnabled()


def test_after_a_total_failure_the_selection_can_be_changed(window, qtbot):
    process(window, qtbot)
    page = go_export(window, qtbot)
    blocker = Path(window.export.destination)
    blocker.parent.mkdir(parents=True, exist_ok=True)
    blocker.write_text("ocupado")
    export_and_wait(window, qtbot, ExportState.FAILED)
    assert page.change_selection.isVisible()
    page.change_selection.click()
    assert window.export.state is ExportState.IDLE and page.formats.isVisible()
    assert not page.result.isVisible()


def test_replacing_the_video_clears_the_export(window, qtbot, make_video):
    process(window, qtbot)
    go_export(window, qtbot)
    export_and_wait(window, qtbot)
    silent = make_video("mudo.mp4", "-f", "lavfi", "-i", "testsrc2=size=160x120:duration=2")
    window.session.open(str(silent), confirmed=True)
    qtbot.waitUntil(lambda: window.session.media.name == "mudo.mp4", timeout=10_000)
    assert window.export.state is ExportState.IDLE
    assert window.export.result is None and window.export.summary is None
    assert 3 not in window.reachable()


def test_it_cannot_be_reached_without_something_to_review(window):
    assert 3 not in window.reachable()
    window.show_stage(3)
    assert window.stages.currentIndex() != 3


def test_nothing_included_explains_why_there_is_nothing_to_export(window, qtbot):
    process(window, qtbot, transcribe=False)
    window.review.toggle_all()
    assert window.review.review.included_count == 0
    window.review_page.export.click()
    assert window.stages.currentIndex() == 3
    assert "No hay texto ni imágenes incluidas" in window.export_page.empty.text()
    assert not window.export_page.start.isEnabled()
    assert not window.export_page.formats.isVisible()


# --- teclado


def focus_order(window, qtbot, steps=40):
    seen = []
    for _ in range(steps):
        qtbot.keyClick(window.focusWidget(), Qt.Key.Key_Tab)
        widget = window.focusWidget()
        if widget is not None and widget not in seen:
            seen.append(widget)
    return seen


def test_everything_can_be_done_with_the_keyboard(window, qtbot):
    process(window, qtbot)
    page = go_export(window, qtbot)
    window.activateWindow()
    page.setFocus()
    window.export_page.change_folder.setFocus()
    reached = focus_order(window, qtbot)
    expected = [page.rows[f].check for f in F] + [
        page.times, page.change_folder, page.back, page.start,
    ]  # fmt: skip
    for widget in expected:
        assert widget in reached, widget.text() if hasattr(widget, "text") else widget
    # Espacio marca y desmarca una casilla
    check = page.rows[F.TXT].check
    check.setFocus()
    qtbot.keyClick(check, Qt.Key.Key_Space)
    assert window.export.checked(F.TXT)
    qtbot.keyClick(check, Qt.Key.Key_Space)
    assert not window.export.checked(F.TXT)
    # Espacio sobre «Exportar» exporta; sobre «Abrir carpeta» lo habría abierto
    page.start.setFocus()
    qtbot.keyClick(page.start, Qt.Key.Key_Space)
    qtbot.waitUntil(lambda: window.export.state is ExportState.DONE, timeout=60_000)
    assert page.open_folder.hasFocus()  # el foco pasa a lo que sigue
    # Volver a revisar con el teclado
    page.back.setFocus()
    qtbot.keyClick(page.back, Qt.Key.Key_Space)
    assert window.stages.currentIndex() == 2


def test_every_control_has_an_accessible_name(window, qtbot):
    process(window, qtbot)
    page = go_export(window, qtbot)
    for fmt in F:
        assert page.rows[fmt].check.text()
    for widget in (page.bar, page.destination, page.items):
        assert widget.accessibleName()
    for fmt in (F.PDF, F.MARKDOWN, F.TXT, F.SRT, F.PNG):
        assert page.rows[fmt].check.accessibleDescription()


@pytest.mark.parametrize("size", [(1920, 1080), (1366, 768), (911, 512), (720, 480)])
def test_everything_fits_at_each_size(window, qtbot, size):
    process(window, qtbot)
    page = go_export(window, qtbot)
    window.resize(*size)
    qtbot.wait(80)
    body = page.body
    assert body.widget().minimumSizeHint().width() <= body.viewport().width()
    # La barra de acciones queda siempre a la vista, aunque el contenido se desplace.
    for button in (page.back, page.start):
        corner = button.mapTo(page, QPoint(button.width(), button.height()))
        assert 0 <= corner.x() <= page.width() and 0 <= corner.y() <= page.height()
    assert QApplication.activeModalWidget() is None
