"""Capturas de la interfaz real con un video sintético, para revisarla y documentarla.

uv run python tools/screenshots.py VIDEO GUION.json CARPETA_DE_SALIDA
uv run python tools/screenshots.py --demo CARPETA_DE_SALIDA     (genera video y guion de ejemplo)
uv run python tools/screenshots.py --dialogos CARPETA_DE_SALIDA (diálogos con el sistema en oscuro)
uv run python tools/screenshots.py --temas CARPETA_DE_SALIDA    (las cuatro etapas en cada tema)
uv run python tools/screenshots.py --readme docs/imagenes       (las imágenes del README)
uv run python tools/screenshots.py --compacta CARPETA_DE_SALIDA (etapas y diálogos a 911 × 512)
uv run python tools/screenshots.py --confirmaciones CARPETA     (avisos antes de perder un trabajo)
uv run python tools/screenshots.py --onedrive CARPETA           (Destino dentro y fuera de OneDrive)
uv run python tools/screenshots.py --reintento CARPETA          (Reintentar sin perder lo hecho)
uv run python tools/screenshots.py --correcciones CARPETA       (pregunta y cuadro final, 911 × 512)
uv run python tools/screenshots.py --metodos CARPETA            (Configurar con cada método elegido)
uv run python tools/screenshots.py --descarga CARPETA           (cada falla al bajar el modelo)
"""

from __future__ import annotations

import errno
import json
import shutil
import sys
import tempfile
import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QMenu, QMessageBox, QWidget

from videoscriptio.application.exports.document import ExportFormat
from videoscriptio.application.ports.exports import Exporter
from videoscriptio.application.ports.jobs import Progress, Stage
from videoscriptio.application.ports.transcription import InstalledModel
from videoscriptio.application.synchronization.process_video import ProcessVideo
from videoscriptio.bootstrap.composition import build_use_cases, build_window
from videoscriptio.bootstrap.main import configure_application
from videoscriptio.bootstrap.settings import load_settings
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.options import CaptureMethod
from videoscriptio.domain.segments import RawSegment
from videoscriptio.infrastructure.media.binaries import locate_binaries
from videoscriptio.infrastructure.media.process import ProcessRunner
from videoscriptio.presentation.components.lost_corrections import LostCorrections
from videoscriptio.presentation.viewmodels.export import ExportState
from videoscriptio.presentation.viewmodels.messages import message
from videoscriptio.presentation.viewmodels.processing import State
from videoscriptio.presentation.views.main_window import MainWindow


def wait(ready: Callable[[], bool], timeout_ms: int = 15_000) -> None:
    loop, timer, limit = QEventLoop(), QTimer(), QTimer()
    timer.timeout.connect(lambda: loop.quit() if ready() else None)
    limit.setSingleShot(True)
    limit.timeout.connect(loop.quit)
    timer.start(30)
    limit.start(timeout_ms)
    loop.exec()
    if not ready():
        raise SystemExit("la interfaz no llegó al estado esperado")


def settle(milliseconds: int = 400) -> None:
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


QUIET = False  # mientras se prepara el estado para otra tanda de capturas


def shoot(window: QWidget, target: Path) -> None:
    QApplication.processEvents()
    if QUIET:
        return
    window.grab().save(str(target))
    print(target)


class ScriptedVoice:
    """Doble del motor de voz: lee un guion JSON [[inicio_ms, fin_ms, texto], …]."""

    def __init__(self, script: Path) -> None:
        self._lines = json.loads(script.read_text("utf8"))

    def execute(self, media, options, workspace, sink, cancellation, collect):  # noqa: ANN001, ANN201
        for start, end, text in self._lines:
            sink.report(Progress(Stage.TRANSCRIBING, end / media.duration_ms))
            collect(RawSegment(start, end, text))
        return "es"


DEMO_COLORS = (
    "0x305080", "0xC08040", "0x407050", "0x804060", "0x508090",
    "0xA09040", "0x605090", "0x408080", "0x906050",
)  # fmt: skip
DEMO_LINES = (
    "Hoy vemos cómo se organiza el trabajo de la semana.",
    "Primero, la lista de tareas pendientes.",
    "Cada tarea tiene una persona responsable.",
    "Después revisamos los plazos acordados.",
    "Este gráfico resume el avance por etapa.",
    "La segunda etapa va un poco más lenta de lo previsto.",
    "Por eso proponemos mover una entrega al viernes.",
    "Aquí está el detalle de los recursos disponibles.",
    "Conviene confirmar quién puede apoyar esa etapa.",
    "Pasamos a los riesgos que identificó el equipo.",
    "El principal es la dependencia de un proveedor externo.",
    "Tenemos un plan alternativo si se retrasa.",
    "Ahora, las decisiones que necesitamos tomar hoy.",
    "Primera: aprobar el nuevo calendario.",
    "Segunda: asignar el presupuesto de la etapa final.",
    "Tercera: definir cómo comunicaremos los cambios.",
    "Resumimos los acuerdos en este último cuadro.",
    "Gracias por su atención. Quedamos atentos a sus comentarios.",
)


def build_demo(folder: Path) -> tuple[Path, Path]:
    """Video de 180 s con nueve láminas y un tono de audio, más su guion. Todo sintético."""
    settings = load_settings()
    binaries = locate_binaries(
        settings.configured_binaries, settings.bundled_binaries, settings.search_path
    )
    slides = ",".join(
        f"drawbox=x=0:y=0:w=iw:h=ih:c={color}:t=fill:enable='between(t,{20 * n},{20 * n + 20})',"
        f"drawbox=x={120 + 40 * n}:y=140:w=520:h=320:c=0xEEF2F4:t=fill:"
        f"enable='between(t,{20 * n},{20 * n + 20})'"
        for n, color in enumerate(DEMO_COLORS)
    )
    video = folder / "demostracion.mp4"
    ProcessRunner().run(
        [
            str(binaries.ffmpeg), "-v", "error", "-y",
            "-f", "lavfi", "-i", "color=0x305080:size=1280x720:rate=30:duration=180",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=16000:duration=180",
            "-vf", slides, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(video),
        ],
        timeout_s=300,
        max_output=100_000,
    )  # fmt: skip
    script = folder / "guion.json"
    lines = [[10_000 * n, 10_000 * n + 8000, text] for n, text in enumerate(DEMO_LINES)]
    script.write_text(json.dumps(lines, ensure_ascii=False), "utf8")
    return video, script


class Gate:
    """Exportador de imágenes que espera una señal: deja ver la pantalla mientras trabaja."""

    format = ExportFormat.PNG

    def __init__(self, inner: Exporter) -> None:
        self.inner = inner
        self.entered, self.release = threading.Event(), threading.Event()

    def export(self, document, images, staged):  # noqa: ANN001, ANN201
        self.entered.set()
        self.release.wait(30)
        return self.inner.export(document, images, staged)


class Broken:
    """Un formato que no se puede guardar, para ver el resultado parcial."""

    def __init__(self, export_format: ExportFormat) -> None:
        self.format = export_format

    def export(self, document, images, staged):  # noqa: ANN001, ANN201
        raise VideoScriptioError(ErrorCode.NO_SPACE)


def export_screens(window: MainWindow, output: Path, neutral: Path) -> None:
    """Etapa Exportar a 1920 × 1080 y 1366 × 768.

    Los formularios muestran un destino neutro que no existe y donde no se escribe. La
    exportación real va a una carpeta temporal; ni el avance ni el resultado muestran su ruta.
    """
    real = Path(tempfile.mkdtemp()) / "Documentos" / "VideoScriptio"
    exporters = window.export._export._exporters
    working = dict(exporters)
    page = window.export_page
    for width, height in ((1920, 1080), (1366, 768)):
        tag = f"{width}x{height}"
        window.resize(width, height)
        window.configure.output_dir = neutral
        window.show_stage(2)
        window.review_page.export.click()
        wait(lambda: window.export.plan is not None)
        settle(600)
        shoot(window, output / f"05-exportar-{tag}.png")
        page.copy_ai.copy.click()
        settle(300)
        shoot(window, output / f"05-para-una-ia-{tag}.png")
        page.rows[ExportFormat.PNG].check.click()
        page.body.verticalScrollBar().setValue(page.body.verticalScrollBar().maximum())
        settle(300)
        shoot(window, output / f"05-markdown-sin-png-{tag}.png")
        page.body.verticalScrollBar().setValue(0)
        page.rows[ExportFormat.PNG].check.click()
        window.configure.output_dir = real
        gate = Gate(working[ExportFormat.PNG])
        exporters[ExportFormat.PNG] = gate
        page.start.click()
        wait(gate.entered.is_set)
        settle(300)
        shoot(window, output / f"05-exportando-{tag}.png")
        gate.release.set()
        wait(lambda: window.export.state is ExportState.DONE, 60_000)
        settle(300)
        shoot(window, output / f"05-terminado-{tag}.png")
        exporters.update(working)
    # Un formato que falla: qué se guardó y el reintento.
    window.show_stage(2)
    window.review_page.export.click()
    wait(lambda: window.export.plan is not None)
    exporters[ExportFormat.TXT] = Broken(ExportFormat.TXT)
    page.rows[ExportFormat.TXT].check.click()
    page.start.click()
    wait(lambda: window.export.state is ExportState.PARTIAL, 60_000)
    settle(300)
    shoot(window, output / "05-parcial-1366x768.png")
    exporters.update(working)
    shutil.rmtree(real.parent.parent, ignore_errors=True)


def theme_screens(window: MainWindow, output: Path, neutral: Path) -> None:
    """Las cuatro etapas en cada tema, la lista de temas abierta y un diálogo de confirmación."""
    stages = (("importar", 0), ("configurar", 1), ("revisar", 2), ("exportar", 3))
    window.resize(1440, 960)
    window.configure.output_dir = neutral
    for key in ("light", "dark", "midnight", "contrast"):
        window.themes.commit(key)  # las preferencias son de una carpeta temporal
        settle(300)
        for number, (name, stage) in enumerate(stages, 1):
            window.show_stage(stage)
            if stage == 3:
                wait(lambda: window.export.plan is not None)
            settle(500)
            shoot(window, output / f"tema-{key}-{number}-{name}.png")
        window.show_stage(2)
        window.header.theme_button.click()
        wait(lambda: window.theme_picker.menu is not None)
        menu = window.theme_picker.menu
        settle(300)
        shoot(menu, output / f"tema-{key}-lista.png")
        menu.close()
        settle(100)
        box = confirmation(window)
        box.show()
        settle(300)
        shoot(box, output / f"tema-{key}-dialogo.png")
        box.close()
    window.themes.commit("light")


def confirmation(window: MainWindow) -> QMessageBox:
    box = QMessageBox(
        QMessageBox.Icon.Warning, "VideoScriptio", "¿Procesar de nuevo?", parent=window
    )
    box.setInformativeText("Se perderá lo que no has exportado: el texto y las capturas.")
    box.addButton("Procesar de nuevo", QMessageBox.ButtonRole.DestructiveRole)
    box.setDefaultButton(box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole))
    return box


def shoot_over(window: QWidget, box: QWidget, target: Path) -> None:
    """La ventana con el cuadro encima, donde quedó. Sin la barra de título del cuadro."""
    QApplication.processEvents()
    picture = window.grab()
    painter = QPainter(picture)
    painter.drawPixmap(box.geometry().topLeft() - window.geometry().topLeft(), box.grab())
    painter.end()
    picture.save(str(target))
    print(target)


def shoot_question(
    trigger: Callable[[], object], target: Path, over: QWidget | None = None
) -> None:
    """Fotografía el cuadro que abre `trigger` y contesta «Cancelar»."""
    shown: list[bool] = []

    def grab() -> None:
        box = QApplication.activeModalWidget()
        if not isinstance(box, QMessageBox):
            QTimer.singleShot(100, grab)
            return
        if over is None:
            shoot(box, target)
        else:
            shoot_over(over, box, target)
        shown.append(True)
        next(button for button in box.buttons() if button.text() == "Cancelar").click()

    QTimer.singleShot(300, grab)
    trigger()
    if not shown:
        raise SystemExit("no apareció el cuadro de confirmación")


def confirmation_screens(window: MainWindow, output: Path, neutral: Path) -> None:
    """Los avisos verdaderos al cerrar, abrir otro video y procesar de nuevo (TC-001)."""
    del window.ask  # vuelve el cuadro real, no la respuesta automática de las otras tandas
    window.resize(1440, 960)
    media = window.session.media
    if media is None:
        raise SystemExit("no hay un video abierto")

    def reprocess() -> None:
        window.show_stage(1)
        window.configure_page.start.click()

    exits: tuple[tuple[str, Callable[[], object]], ...] = (
        ("cerrar", window.close),
        ("abrir-otro-video", lambda: window.session.open(media.source)),
        ("procesar-de-nuevo", reprocess),
    )
    for name, trigger in exits:
        shoot_question(trigger, output / f"confirmacion-{name}.png")
    # Con solo las imágenes exportadas, el aviso nombra lo que sigue pendiente: el texto.
    window.configure.output_dir = Path(tempfile.mkdtemp())

    def export_only(*chosen: ExportFormat) -> None:
        window.show_stage(3)
        wait(lambda: window.export.plan is not None)
        for fmt in (ExportFormat.PDF, ExportFormat.MARKDOWN, ExportFormat.TXT, ExportFormat.PNG):
            window.export.toggle(fmt, fmt in chosen)
        window.export_page.start.click()
        wait(lambda: window.export.state is ExportState.DONE, 60_000)

    export_only(ExportFormat.PNG)
    shoot_question(window.close, output / "confirmacion-cerrar-tras-exportar-solo-png.png")
    # Cambiar la selección y guardar solo el texto: quedan pendientes las imágenes.
    window.show_stage(2)
    window.review.include(window.review.review.captures[0].id, False)
    export_only(ExportFormat.TXT)
    shoot_question(window.close, output / "confirmacion-cerrar-tras-exportar-solo-txt.png")
    window.ask = lambda *_: True


SYNCED = Path("C:/Documentos/OneDrive")  # inventada: hace de carpeta de OneDrive


def onedrive_screens(window: MainWindow, output: Path, neutral: Path) -> None:
    """Destino dentro de OneDrive, con el aviso, y fuera, sin él; en Configurar y en Exportar."""
    window.resize(1440, 960)
    for name, folder in (("dentro", SYNCED / "VideoScriptio"), ("fuera", neutral)):
        window.configure.choose_output(str(folder))
        window.show_stage(1)
        settle(500)
        shoot(window, output / f"destino-{name}-de-onedrive.png")
        window.show_stage(3)
        window.export.refresh()
        wait(lambda: window.export.plan is not None)
        settle(500)  # los avisos agrandan la página: recién después se baja hasta el final
        bar = window.export_page.body.verticalScrollBar()
        bar.setValue(bar.maximum())
        settle(200)
        shoot(window, output / f"exportar-{name}-de-onedrive.png")


class Interrupted:
    """Una tarea que se corta la primera vez, después de entregar `keep` resultados."""

    def __init__(self, inner, keep: int, code: ErrorCode) -> None:  # noqa: ANN001
        self.inner, self.keep, self.code = inner, keep, code
        self.pending = True

    def execute(self, media, options, workspace, sink, cancellation, collect):  # noqa: ANN001, ANN201
        cut, self.pending = self.pending, False
        taken = 0

        def limited(item: object) -> None:
            nonlocal taken
            if cut and taken == self.keep:
                raise VideoScriptioError(self.code)
            taken += 1
            collect(item)

        return self.inner.execute(media, options, workspace, sink, cancellation, limited)


def retry_screens(window: MainWindow, output: Path, neutral: Path) -> None:
    """«Reintentar» conserva lo hecho: Revisar antes y después, y el cuadro que pregunta."""
    window.resize(1440, 960)
    window.configure.output_dir = neutral
    process = window.processing._process
    extraction, voice = process._extract_captures, process._transcribe

    def process_partially() -> None:
        window.show_stage(1)
        window.configure.update(
            method=CaptureMethod.INTERVAL, interval_ms=20_000, skip_similar=False
        )
        window.configure_page.start.click()
        wait(lambda: window.processing.state is State.PARTIAL, 60_000)
        settle(500)

    def correct() -> None:
        window.show_stage(2)
        window.review.edit("s000001", f"{DEMO_LINES[0]} (corregido a mano)")

    def shoot_from_the_top(name: str) -> None:
        settle(800)
        # La lista sigue al video; se sube para que la frase corregida salga en la imagen.
        window.review_page.transcript.scrollToTop()
        shoot(window, output / name)

    # Fallan las capturas: el texto no se repite y no hay nada que preguntar.
    process._extract_captures = Interrupted(extraction, 4, ErrorCode.ENGINE_FAILED)
    process_partially()
    shoot(window, output / "reintento-1-proceso-incompleto.png")
    correct()
    window.review.include(window.review.review.captures[1].id, False)
    window.player.seek(33_000)
    wait(lambda: window.review.position_ms == 33_000)
    window.review_page.capture.click()
    wait(lambda: not window.review.capturing)
    shoot_from_the_top("reintento-2-revisar-antes.png")
    window.show_stage(1)
    window.processing_page.retry.click()
    wait(lambda: window.processing.state is State.DONE, 60_000)
    shoot_from_the_top("reintento-3-revisar-despues.png")
    # Falla la transcripción y hay una corrección: pregunta antes de repetirla.
    process._extract_captures = extraction
    process._transcribe = Interrupted(voice, 8, ErrorCode.TRANSCRIPTION_FAILED)
    process_partially()
    correct()
    window.show_stage(1)
    del window.ask  # vuelve el cuadro real
    shoot_question(window.processing_page.retry.click, output / "reintento-4-pregunta.png")
    window.ask = lambda *_: True


class Reheard:
    """La segunda transcripción oye distinto las frases tercera y quinta."""

    def __init__(self, inner) -> None:  # noqa: ANN001
        self.inner = inner

    def execute(self, media, options, workspace, sink, cancellation, collect):  # noqa: ANN001, ANN201
        heard: list[RawSegment] = []

        def changed(line: RawSegment) -> None:
            if len(heard) in (2, 4):
                line = replace(line, text=f"Bueno, {line.text[0].lower()}{line.text[1:]}")
            heard.append(line)
            collect(line)

        return self.inner.execute(media, options, workspace, sink, cancellation, changed)


def lost_screens(window: MainWindow, output: Path, neutral: Path) -> None:
    """«Reintentar»: la pregunta y el cuadro de lo que no calzó, a 911 × 512, claro y oscuro."""
    window.resize(911, 512)
    window.configure.output_dir = neutral
    process = window.processing._process
    voice = process._transcribe
    for theme, tag in (("light", "claro"), ("dark", "oscuro")):
        window.themes.commit(theme)
        process._transcribe = Interrupted(voice, 8, ErrorCode.TRANSCRIPTION_FAILED)
        window.show_stage(1)
        window.configure.update(
            method=CaptureMethod.INTERVAL, interval_ms=20_000, skip_similar=False
        )
        window.configure_page.start.click()
        wait(lambda: window.processing.state is State.PARTIAL, 60_000)
        window.show_stage(2)
        for number in (1, 3, 5):
            window.review.edit(f"s{number:06d}", f"{DEMO_LINES[number - 1]} (corregido a mano)")
        window.show_stage(1)
        settle(500)
        del window.ask  # vuelve el cuadro real
        shoot_question(
            window.processing_page.retry.click, output / f"911x512-pregunta-{tag}.png", window
        )
        window.ask = lambda *_: True
        process._transcribe = Reheard(voice)
        window.processing_page.retry.click()
        wait(lambda: window.processing.state is State.DONE, 60_000)
        settle(800)
        box = window.findChild(LostCorrections)
        if box is None or not box.isVisible():
            raise SystemExit("no apareció el cuadro de correcciones")
        shoot_over(window, box, output / f"911x512-cuadro-final-{tag}.png")
        box.reject()
        window.resize(1440, 960)  # más grande, para que se vea la frase que conservó su corrección
        settle(500)
        window.review_page.transcript.scrollToTop()
        settle(300)
        shoot(window, output / f"revisar-despues-{tag}.png")
        window.resize(911, 512)
    process._transcribe = voice
    window.themes.commit("light")


def method_screens(window: MainWindow, output: Path, neutral: Path) -> None:
    """Configurar con cada método elegido en la lista real, como lo hace la persona."""
    window.resize(1440, 960)
    window.configure.output_dir = neutral
    window.show_stage(1)
    combo = window.configure_page.method
    for text, name in (
        ("Intervalo", "intervalo"),
        ("Cambio visual", "cambio-visual"),
        ("Manual", "manual"),
        ("Híbrido", "hibrido"),
    ):
        combo.showPopup()
        view = combo.view()
        view.setCurrentIndex(view.model().index(combo.findText(text), 0))
        QTest.keyClick(view, Qt.Key.Key_Return)
        if combo.currentText() != text:
            raise SystemExit(f"la lista no quedó en {text}")
        settle(500)  # las filas cambian el alto de la página: recién después se baja al final
        bar = window.configure_page.verticalScrollBar()
        bar.setValue(bar.maximum())
        settle(200)
        shoot(window, output / f"configurar-{name}.png")


class NoDownload:
    """Una descarga que siempre falla con lo indicado. No usa la red."""

    def __init__(self, error: Exception) -> None:
        self.error = error

    def fetch(self, url, consume, offset=0, restart=lambda: None):  # noqa: ANN001, ANN201
        raise self.error


def download_screens(window: MainWindow, output: Path, neutral: Path) -> None:
    """Cada falla al bajar el modelo, con «Reintentar» y «Usar uno de mi equipo»."""
    window.configure.output_dir = neutral
    window.show_stage(1)
    page, model = window.configure_page, window.configure.model
    failures = (
        ("sin-conexion", VideoScriptioError(ErrorCode.DOWNLOAD_OFFLINE)),
        ("certificado", VideoScriptioError(ErrorCode.DOWNLOAD_CERTIFICATE)),
        ("error-502", VideoScriptioError(ErrorCode.DOWNLOAD_HTTP, 502)),
        ("sin-espacio", OSError(errno.ENOSPC, "disco lleno")),
    )
    for width, height in ((1440, 960), (911, 512)):
        window.resize(width, height)
        for name, error in failures:
            model._models._models._downloader = NoDownload(error)
            model.install("small")
            wait(lambda: not model.downloading)
            settle(500)
            page.ensureWidgetVisible(page.model_folder_hint, 0, 20)
            settle(200)
            shoot(window, output / f"descarga-{name}-{width}x{height}.png")


def readme_screens(window: MainWindow, output: Path, neutral: Path) -> None:
    """Las cuatro imágenes que enlaza el README, a 1440 × 960."""
    window.resize(1440, 960)
    window.configure.output_dir = neutral
    for theme, stage, name in (
        ("light", 1, "configurar"),
        ("light", 2, "revisar-claro"),
        ("light", 3, "exportar"),
        ("dark", 2, "revisar-oscuro"),
    ):
        window.themes.commit(theme)
        window.show_stage(stage)
        if stage == 3:
            wait(lambda: window.export.plan is not None)
        settle(500)
        shoot(window, output / f"{name}.png")
    window.themes.commit("light")


def compact_screens(window: MainWindow, output: Path, neutral: Path) -> None:
    """Las cuatro etapas y dos diálogos a 911 × 512, la ventana más chica que se revisa."""
    window.resize(911, 512)
    window.configure.output_dir = neutral
    for stage, name in enumerate(("importar", "configurar", "revisar", "exportar")):
        window.show_stage(stage)
        if stage == 3:
            wait(lambda: window.export.plan is not None)
        settle(500)
        shoot(window, output / f"911x512-{stage + 1}-{name}.png")
    blocked = QMessageBox(
        QMessageBox.Icon.Critical,
        "VideoScriptio",
        message(ErrorCode.DATA_FOLDER_BLOCKED),
        parent=window,
    )
    for box, name in ((confirmation(window), "confirmacion"), (blocked, "datos-anteriores")):
        box.show()
        settle(300)
        shoot(box, output / f"911x512-dialogo-{name}.png")
        box.close()


def dialog_screens(output: Path) -> None:
    """Diálogos y menús con Windows simulado en modo oscuro: deben salir claros y legibles."""
    app = QApplication([])
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    dark = QPalette()
    dark.setColor(QPalette.ColorRole.Window, QColor("#202020"))
    dark.setColor(QPalette.ColorRole.WindowText, QColor("#F0F0F0"))
    dark.setColor(QPalette.ColorRole.Base, QColor("#101010"))
    dark.setColor(QPalette.ColorRole.Text, QColor("#F0F0F0"))
    app.setPalette(dark)
    configure_application(app)
    output.mkdir(parents=True, exist_ok=True)
    box = QMessageBox(
        QMessageBox.Icon.Question,
        "VideoScriptio",
        "¿Descargar el modelo de voz?",
    )
    box.addButton("Descargar", QMessageBox.ButtonRole.AcceptRole)
    box.setDefaultButton(box.addButton("Ahora no", QMessageBox.ButtonRole.RejectRole))
    box.show()
    shoot(box, output / "dialogo-modelo.png")
    box.close()
    menu = QMenu()
    for text in ("Copiar", "Pegar", "Seleccionar todo"):
        menu.addAction(text)
    menu.actions()[1].setEnabled(False)
    menu.show()
    shoot(menu, output / "menu-contextual.png")
    menu.close()
    combo = QComboBox()
    combo.addItems(["Automático", "Español", "English"])
    combo.show()
    combo.showPopup()
    QApplication.processEvents()
    shoot(combo.view().window(), output / "desplegable.png")
    combo.hidePopup()
    combo.close()


def main() -> None:
    global QUIET
    if sys.argv[1] == "--dialogos":
        dialog_screens(Path(sys.argv[2]))
        return
    batch = {
        "--temas": theme_screens,
        "--readme": readme_screens,
        "--compacta": compact_screens,
        "--confirmaciones": confirmation_screens,
        "--onedrive": onedrive_screens,
        "--reintento": retry_screens,
        "--correcciones": lost_screens,
        "--metodos": method_screens,
        "--descarga": download_screens,
    }.get(sys.argv[1])
    QUIET = batch is not None  # de una tanda aparte solo se guardan sus capturas
    if sys.argv[1] == "--demo" or batch:
        output = Path(sys.argv[2])
        video, script = build_demo(Path(tempfile.mkdtemp()))
    else:
        video, script, output = (Path(argument) for argument in sys.argv[1:4])
    output.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    configure_application(app)
    # Carpeta de destino neutra: la real contiene el nombre de la persona y de su organización.
    neutral = Path("C:/Documentos/VideoScriptio")
    settings = replace(
        load_settings(),
        data_dir=Path(tempfile.mkdtemp()),
        output_dir=neutral,
        synced_folders=(SYNCED,),
    )
    use_cases = build_use_cases(settings)
    original = use_cases.process_video
    process = ProcessVideo(original._extract_captures, ScriptedVoice(script), original._journal)
    window = build_window(replace(use_cases, process_video=process), settings)
    window.ask = lambda *_: True
    window.show()
    shoot(window, output / "01-importar.png")
    window.session.open(str(video.resolve()))
    wait(lambda: window.configure_page.surface._frame.isValid())
    shoot(window, output / "02-sin-modelo.png")
    model = window.configure.model
    # Una carpeta a la que le falta casi todo: la fila explica qué le falta.
    broken = Path(tempfile.mkdtemp()) / "mi-modelo"
    broken.mkdir()
    (broken / "model.bin").write_bytes(b"0" * 2048)
    model.use_file(str(broken / "model.bin"))
    wait(lambda: bool(model.error))
    window.configure.changed.emit()
    settle()
    shoot(window, output / "02-modelo-carpeta-que-no-sirve.png")
    # Con el modelo preciso en uso y la velocidad de este equipo ya medida.
    model._installed = InstalledModel("Whisper large-v3 turbo", "/", "precise")
    model._offers = tuple(replace(o, installed=o.key == "precise") for o in model._offers)
    model.error = ""
    model.notice = "Ahora se usa: Precisa (Whisper large-v3 turbo)."
    window.configure.changed.emit()
    window.player.seek(62_000)
    wait(lambda: window.player.position_ms == 62_000 and bool(window.review.waveform), 60_000)
    settle()
    shoot(window, output / "02-configurar.png")
    window.configure_page.names.setText("Marcela Soto, Ximena Aravena")
    window.configure.update(hotwords="Marcela Soto, Ximena Aravena")
    settle()
    shoot(window, output / "02-configurar-nombres-y-modelos.png")
    window.configure.update(method=CaptureMethod.HYBRID, interval_ms=60_000)
    window.configure_page.start.click()
    wait(lambda: (window.processing.percent or 0) >= 36)
    shoot(window, output / "03-procesando.png")
    wait(lambda: window.stages.currentIndex() == 2, 120_000)
    window.review.include(window.review.review.captures[4].id, False)
    settle(800)
    if batch:
        QUIET = False
        batch(window, output, neutral)
        window.close()
        return
    shoot(window, output / "04-revision.png")
    window.review_page.copy_ai.copy.click()
    settle()
    shoot(window, output / "04-copiar-para-una-ia.png")
    window.review_page.edit.click()
    transcript = window.review_page.transcript
    transcript.edit(transcript.model().index(1))
    settle()
    shoot(window, output / "04-corrigiendo.png")
    window.review_page.edit.click()
    for width, height in ((1366, 768), (911, 512)):
        window.resize(width, height)
        settle()
        shoot(window, output / f"04-revision-{width}x{height}.png")
    export_screens(window, output, neutral)
    window.close()


if __name__ == "__main__":
    main()
