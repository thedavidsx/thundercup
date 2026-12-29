"""Markdown. El texto del video es un dato sin confianza: se escapa entero."""

from __future__ import annotations

import re

from videoscriptio.application.exports.document import ExportCapture, ExportDocument, ExportFormat
from videoscriptio.application.ports.exports import ImageSource, StagedExport

_SPECIAL = re.compile(r"([\\`*_\[\]()<>#!|~&])")
_LIST_START = re.compile(r"^(\d+)\.")
_BLOCK_START = re.compile(r"^[-+=]")
_URL_COLON = re.compile(r"(?<=\w):(?=//)")


def escape(text: str) -> str:
    """Cada carácter con significado va precedido de «\\», que CommonMark acepta ante cualquier
    signo ASCII. Así `<script>`, `![x](y)` y `-->` salen como texto y no como etiqueta, imagen
    ni enlace.
    """
    text = _SPECIAL.sub(r"\\\1", text)
    text = _URL_COLON.sub(r"\\:", text)  # que `https://…` no se vuelva enlace
    text = _LIST_START.sub(r"\1\\.", text)
    return _BLOCK_START.sub(r"\\\g<0>", text)


def _image(document: ExportDocument, capture: ExportCapture) -> str:
    label = f"Captura {capture.number}"
    if document.show_times:
        label = f"{label} · {document.clock(capture.time_ms)}"
    # Ruta relativa a este archivo, con nombre propio: no lleva nada del texto del video.
    return f"![{label}]({capture.relative_path})"


class MarkdownExporter:
    format = ExportFormat.MARKDOWN

    def export(self, document: ExportDocument, images: ImageSource, staged: StagedExport) -> None:
        blocks = [f"# {escape(document.title)}"]
        for entry in document.entries:
            if entry.text is not None:
                if document.show_times:
                    # Su propia línea en negrita, sin signos con significado: se ve igual en
                    # cualquier visor y el texto queda aparte, en su párrafo.
                    blocks.append(f"**{document.clock(entry.start_ms)}**")
                blocks.append(escape(entry.text))
            blocks.extend(_image(document, capture) for capture in entry.captures)
        staged.write(
            document.file_name(ExportFormat.MARKDOWN), ("\n\n".join(blocks) + "\n").encode("utf-8")
        )
