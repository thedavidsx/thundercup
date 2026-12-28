"""Auditoría de las dependencias que se distribuyen. Usa red (consulta bases de vulnerabilidades).

uv run python tools/audit.py

Solo mira lo que viaja en el producto, con las huellas del bloqueo (`uv.lock`); las herramientas
de desarrollo quedan fuera. La comparten `tools/check.py` completo y quien arma el paquete.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parents[1]

# Hallazgos aceptados: identificador -> motivo y cuándo volver a mirar. Solo se acepta uno con su
# motivo escrito; los demás hacen fallar la auditoría. Detalle en docs/inventario.md.
ACCEPTED: dict[str, str] = {
    "CVE-2026-137940": (
        "pillow 13.0.0, sin versión corregida (revisado el 26 y el 27-dic-2026). Afecta a "
        "ImageMath y a TIFF manipulados; VideoScriptio no usa ImageMath y Pillow solo lee JPEG que "
        "genera el propio programa. Volver a mirar cuando haya versión corregida."
    ),
}


def export_requirements(destination: Path) -> None:
    subprocess.run(  # solo lo que se distribuye, con las huellas del bloqueo
        ["uv", "export", "--frozen", "--no-dev", "--no-emit-project", "-q", "-o", str(destination)],  # noqa: S607
        cwd=ROOT,
        check=True,
    )


def command(requirements: Path) -> list[str]:
    ignored = [f"--ignore-vuln={identifier}" for identifier in ACCEPTED]
    return [
        sys.executable, "-m", "pip_audit",
        "-r", str(requirements), "--require-hashes", "--disable-pip", *ignored,
    ]  # fmt: skip


def main() -> int:
    requirements = Path(tempfile.mkdtemp()) / "requirements.txt"
    export_requirements(requirements)
    for identifier, reason in ACCEPTED.items():
        print(f"Aceptado {identifier}: {reason}")
    return subprocess.run(command(requirements), cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
