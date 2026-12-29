"""PDF con ReportLab: texto e imágenes en orden, con la fuente Vera incrustada.

Todo texto del video es un dato sin confianza: se escapa antes de entrar a un párrafo y los
caracteres que Vera no cubre se cambian por «?» y se avisan, nunca se pierden en silencio.

Cada imagen espera como JPEG temporal en la carpeta del trabajo y se lee recién al dibujarla:
en memoria quedan los JPEG, nunca los píxeles de todas las capturas.
"""

from __future__ import annotations

import contextlib
import functools
import hashlib
import io
from pathlib import Path

import cv2
import numpy as np
import reportlab
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    Flowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from videoscriptio.application.exports.document import (
    ExportDocument,
    ExportFormat,
    ExportWarning,
    WarningKind,
)
from videoscriptio.application.ports.exports import ImageSource, StagedExport
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_FONT = "ScriptioVera"
_FONT_BOLD = "ScriptioVera-Bold"
_FONTS = Path(reportlab.__file__).parent / "fonts"
_MAX_IMAGE_WIDTH = 1280  # px: lo bastante para leer una lámina, sin inflar el archivo
_JPEG_QUALITY = 82
_MAX_REPORTED = 20
_REPLACEMENT = "?"
_TIME_COLOR = "#1D4ED8"  # el azul de acción de la interfaz (tokens.ACTION)
_TIME_GAP = 10  # pt entre la columna del tiempo y la del texto


@functools.cache
def _register() -> TTFont:
    regular = TTFont(_FONT, str(_FONTS / "Vera.ttf"))
    pdfmetrics.registerFont(regular)
    pdfmetrics.registerFont(TTFont(_FONT_BOLD, str(_FONTS / "VeraBd.ttf")))
    pdfmetrics.registerFontFamily(_FONT, normal=_FONT, bold=_FONT_BOLD)
    return regular


def xml_escape(text: str) -> str:
    """Lo que el párrafo de ReportLab leería como marcado pasa a ser texto."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class _Text:
    """Deja el texto en lo que Vera sabe dibujar y recuerda lo que tuvo que cambiar."""

    def __init__(self) -> None:
        self._glyphs = _register().face.charToGlyph
        self.missing: set[str] = set()

    def clean(self, text: str) -> str:
        out = []
        for char in " ".join(text.split()):  # saltos y tabulaciones pasan a espacio
            if ord(char) in self._glyphs:
                out.append(char)
            else:
                self.missing.add(char)
                out.append(_REPLACEMENT)
        return "".join(out)

    def markup(self, text: str) -> str:
        return xml_escape(self.clean(text))  # `<`, `>` y `&` no son marcado del PDF


def _reduce(png: bytes) -> tuple[bytes, int, int]:
    """JPEG de hasta 1280 px de ancho. Una lámina con texto sigue legible y pesa una fracción."""
    if not png.startswith(_PNG_SIGNATURE):
        raise VideoScriptioError(ErrorCode.EXPORT_INVALID)
    image = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise VideoScriptioError(ErrorCode.EXPORT_INVALID)
    height, width = image.shape[:2]
    if width > _MAX_IMAGE_WIDTH:
        scale = _MAX_IMAGE_WIDTH / width
        image = cv2.resize(
            image, (_MAX_IMAGE_WIDTH, max(1, round(height * scale))), interpolation=cv2.INTER_AREA
        )
    done, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, _JPEG_QUALITY])
    if not done:
        raise VideoScriptioError(ErrorCode.EXPORT_INVALID)
    return bytes(encoded), image.shape[1], image.shape[0]


class _DeferredJpeg(ImageReader):  # type: ignore[misc]
    """Un JPEG que sigue en disco. ReportLab lo lee una vez y copia sus bytes sin decodificar.

    No llama a `ImageReader.__init__`, que abre y conserva la imagen. `drawImage` usa
    `getRGBData` solo para nombrar la imagen dentro del PDF: la huella del JPEG sirve igual, no
    depende de la ruta (dos exportaciones siguen idénticas) y dos imágenes iguales entran una vez.
    """

    def __init__(self, path: str, size: tuple[int, int], digest: bytes) -> None:
        self._path = Path(path)
        self._dataA = None  # un JPEG no tiene transparencia
        self.pixels = size
        # Los dos nombres los fija ReportLab.
        self.getSize = lambda: size
        self.getRGBData = lambda: digest

    def jpeg_fh(self) -> io.BytesIO:
        try:
            return io.BytesIO(self._path.read_bytes())
        except OSError as error:
            raise VideoScriptioError(ErrorCode.WORKSPACE_FAILED) from error


class _Picture(Flowable):  # type: ignore[misc]
    """La imagen en la página. `platypus.Image` no acepta un lector propio."""

    def __init__(self, source: _DeferredJpeg, width: float, max_height: float) -> None:
        super().__init__()
        pixel_width, pixel_height = source.pixels
        scale = min(width / pixel_width, max_height / pixel_height)
        self._source = source
        self.width, self.height = pixel_width * scale, pixel_height * scale
        self.hAlign = "LEFT"

    def wrap(self, available_width: float, available_height: float) -> tuple[float, float]:
        return self.width, self.height

    def draw(self) -> None:
        self.canv.drawImage(self._source, 0, 0, self.width, self.height, mask="auto")


class PdfExporter:
    format = ExportFormat.PDF

    def export(
        self, document: ExportDocument, images: ImageSource, staged: StagedExport
    ) -> list[ExportWarning]:
        temporaries: list[str] = []  # solo los que escribe esta exportación
        try:
            return self._export(document, images, staged, temporaries)
        finally:
            for name in temporaries:
                # Si uno está tomado (antivirus), se va con la carpeta del trabajo.
                with contextlib.suppress(OSError):
                    images.remove(name)

    def _export(
        self,
        document: ExportDocument,
        images: ImageSource,
        staged: StagedExport,
        temporaries: list[str],
    ) -> list[ExportWarning]:
        text = _Text()
        title = text.clean(document.title)
        body = ParagraphStyle(
            "body", fontName=_FONT, fontSize=10.5, leading=15, alignment=TA_LEFT, spaceAfter=8
        )
        head = ParagraphStyle(
            "head", parent=body, fontName=_FONT_BOLD, fontSize=18, leading=22, spaceAfter=14
        )
        margin = 2 * cm
        width, height = A4
        content = width - 2 * margin
        # Con tiempos hay dos columnas. El tiempo, de cifras iguales, ocupa lo que mide el más
        # largo; sin ellos el texto usa todo el ancho.
        sample = "00:00:00" if document.long_clock else "00:00"
        column = (
            pdfmetrics.stringWidth(sample, _FONT, 10.5) + _TIME_GAP if document.show_times else 0
        )
        # El tiempo va como viñeta del párrafo: ReportLab la dibuja en la primera línea y, si el
        # párrafo pasa de página, lo que sigue conserva la sangría de la columna del texto.
        spoken = ParagraphStyle(
            "spoken",
            parent=body,
            leftIndent=column,
            bulletIndent=0,
            bulletFontName=_FONT,
            bulletFontSize=10.5,
            bulletColor=HexColor(_TIME_COLOR),
        )
        small = ParagraphStyle(
            "small", parent=body, fontSize=8, leading=10, textColor=HexColor(_TIME_COLOR)
        )
        story: list[Flowable] = [Paragraph(xml_escape(title), head)]
        for entry in document.entries:
            if entry.text is not None:
                mark = document.clock(entry.start_ms) if document.show_times else None
                story.append(Paragraph(text.markup(entry.text), spoken, bulletText=mark))
            for capture in entry.captures:
                jpeg, pixel_width, pixel_height = _reduce(images.read(capture.source))
                name = f"pdf-{len(temporaries) + 1:06d}.jpg"
                images.write(name, jpeg)
                temporaries.append(name)
                reader = _DeferredJpeg(
                    images.path(name), (pixel_width, pixel_height), hashlib.sha256(jpeg).digest()
                )
                picture = _Picture(reader, content - column, (height - 2 * margin) * 0.6)
                cells: list[list[Flowable]] = [[picture]]
                if document.show_times:
                    # El tiempo es un dato de la captura; va pegado a ella entre páginas.
                    cells.append([Paragraph(document.clock(capture.time_ms), small)])
                block = Table(cells, colWidths=[content], hAlign="LEFT")
                block.setStyle(
                    TableStyle(
                        [
                            ("LEFTPADDING", (0, 0), (-1, -1), column),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                            ("TOPPADDING", (0, 0), (-1, -1), 0),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                        ]
                    )
                )
                story.append(KeepTogether([block]))
                story.append(Spacer(1, 10))

        def number_pages(canvas: Canvas, _document: object) -> None:
            canvas.setFont(_FONT, 9)
            canvas.drawCentredString(width / 2, margin / 2, f"Página {canvas.getPageNumber()}")

        buffer = io.BytesIO()
        template = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=margin,
            rightMargin=margin,
            topMargin=margin,
            bottomMargin=margin,
            title=title,
            author="",
            creator="VideoScriptio",
            invariant=1,  # sin fecha ni identificador al azar: dos salidas iguales son idénticas
        )
        template.build(story, onFirstPage=number_pages, onLaterPages=number_pages)
        staged.write(document.file_name(ExportFormat.PDF), buffer.getvalue())
        if not text.missing:
            return []
        shown = "".join(sorted(text.missing))[:_MAX_REPORTED]
        return [ExportWarning(ExportFormat.PDF, WarningKind.MISSING_GLYPHS, shown)]
