"""Exporta un PDF con muchas capturas de 1920×1080 y escribe la memoria máxima del proceso.

Corre aparte: el máximo es de todo el proceso y el de las pruebas arrastraría lo anterior.

    python pdf_memory.py CARPETA CAPTURAS
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

from measure_captures import peak_memory_mb

from videoscriptio.application.exports.document import ExportFormat, ExportOptions
from videoscriptio.application.exports.export_document import ExportDocumentUseCase
from videoscriptio.domain.captures import Capture, CaptureOrigin
from videoscriptio.domain.segments import Segment
from videoscriptio.infrastructure.exporters.pdf import PdfExporter
from videoscriptio.infrastructure.filesystem.output_folder import DestinationFolder
from videoscriptio.infrastructure.filesystem.workspace import WorkspaceRoot


def slide(number: int) -> bytes:
    """Una lámina con fondo degradado y varias líneas de texto, distinta en cada número."""
    ramp = np.linspace(40, 230, 1920, dtype=np.uint8)
    image = np.dstack([np.tile(ramp, (1080, 1))] * 3).copy()
    for line in range(14):
        cv2.putText(
            image,
            f"Lamina {number:04d}, linea {line:02d}: resultados del periodo",
            (80, 90 + line * 70),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.6,
            (20, 20, 20),
            3,
        )
    done, data = cv2.imencode(".png", image)
    assert done
    return bytes(data)


def main() -> None:
    folder, count = Path(sys.argv[1]), int(sys.argv[2])
    workspace = WorkspaceRoot(folder / "trabajos").create()
    captures, segments = [], []
    for number in range(count):
        name = f"c{number:09d}.png"
        workspace.write(name, slide(number))
        captures.append(Capture(name[:-4], number * 15_000, name, CaptureOrigin.MANUAL))
        start = number * 15_000
        segments.append(Segment(f"s{number}", start, start + 10_000, f"Frase {number}."))
    cases = ExportDocumentUseCase({ExportFormat.PDF: PdfExporter()}, DestinationFolder())
    result = cases.execute(
        "Clase",
        segments,
        captures,
        ExportOptions(frozenset({ExportFormat.PDF})),
        str(folder / "salida"),
        workspace,
    )
    pdf = (folder / "salida" / result.folder_name / "Clase.pdf").read_bytes()
    values = (peak_memory_mb(), pdf.count(b"/Subtype /Image"), len(pdf), len(result.failed))
    sys.stdout.write(" ".join(map(str, values)))
    workspace.discard()


if __name__ == "__main__":
    main()
