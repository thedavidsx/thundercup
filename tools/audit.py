"""Auditoría de las dependencias que se distribuyen. Usa red (consulta bases de vulnerabilidades).

uv run python tools/audit.py

Solo mira lo que viaja en el producto, con las huellas del bloqueo (`uv.lock`); las herramientas
de desarrollo quedan fuera. La comparten `tools/check.py` completo y quien arma el paquete.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).parents[1]


class Accepted(NamedTuple):
    reason: str
    expires: date  # último día en que vale; después la auditoría falla hasta volver a decidir


# Hallazgos aceptados, con su motivo y hasta cuándo. Los demás hacen fallar la auditoría, y uno
# vencido también, aunque el paquete ya no esté afectado. Detalle en docs/inventario.md.
ACCEPTED: dict[str, Accepted] = {
    "CVE-2026-137940": Accepted(
        "pillow 13.0.0, sin versión corregida (revisado el 26 y el 27-dic-2026). Afecta a "
        "ImageMath y a TIFF manipulados; VideoScriptio no usa ImageMath y Pillow solo lee JPEG que "
        "genera el propio programa. Actualizar a Pillow 13.1.0 cuando se publique.",
        date(2027, 1, 15),
    ),
}


def export_requirements(destination: Path) -> None:
    subprocess.run(  # solo lo que se distribuye, con las huellas del bloqueo
        ["uv", "export", "--frozen", "--no-dev", "--no-emit-project", "-q", "-o", str(destination)],  # noqa: S607
        cwd=ROOT,
        check=True,
    )


def expired(today: date) -> list[str]:
    return [identifier for identifier, finding in ACCEPTED.items() if today > finding.expires]


def command(requirements: Path, today: date) -> list[str]:
    ignored = [f"--ignore-vuln={name}" for name in ACCEPTED if name not in expired(today)]
    return [
        sys.executable, "-m", "pip_audit",
        "-r", str(requirements), "--require-hashes", "--disable-pip", *ignored,
    ]  # fmt: skip


def main() -> int:
    requirements = Path(tempfile.mkdtemp()) / "requirements.txt"
    export_requirements(requirements)
    today = date.today()  # basta la fecha de quien audita
    for identifier, finding in ACCEPTED.items():
        state = "Vencida" if identifier in expired(today) else "Aceptado"
        print(f"{state} {identifier} (vale hasta el {finding.expires}): {finding.reason}")
    found = subprocess.run(command(requirements, today), cwd=ROOT, check=False).returncode
    return 1 if found or expired(today) else 0


if __name__ == "__main__":
    raise SystemExit(main())
