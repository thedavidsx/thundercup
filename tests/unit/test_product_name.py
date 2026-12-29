"""El nombre anterior queda escrito solo donde hace falta reconocerlo (D23)."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).parents[2]
OLD_NAME = re.compile(rb"thunder[\s_-]*cup", re.IGNORECASE)
ALLOWED_FILES = {
    "src/videoscriptio/infrastructure/filesystem/migration.py",
    "packaging/instalar.ps1",
    "tests/unit/test_data_migration.py",
    "tests/unit/test_installer_rename.py",
    "tests/unit/test_product_name.py",
}
ALLOWED_FOLDERS = ("docs/auditoria/",)
# Archivos donde el nombre anterior solo puede estar en una parte.
ALLOWED_PARTS = {
    "docs/decisiones.md": re.compile(rb"\A.*?(?=^## D24\b|\Z)", re.DOTALL | re.MULTILINE),
    "docs/guia_de_uso.md": re.compile(
        "^### Si venías de ThunderCup$.*?(?=^\\*\\*|^#)".encode(), re.DOTALL | re.MULTILINE
    ),
}


def misplaced(name: str, content: bytes) -> bool:
    """Si el archivo, por su ruta o su contenido, nombra lo anterior donde no corresponde."""
    if name in ALLOWED_FILES or name.startswith(ALLOWED_FOLDERS):
        return False
    content = content.replace(b"\r\n", b"\n")
    if name in ALLOWED_PARTS:
        content = ALLOWED_PARTS[name].sub(b"", content, count=1)
    return bool(OLD_NAME.search(name.encode()) or OLD_NAME.search(content))


def project_files() -> list[str]:
    """Lo versionado y lo nuevo que git no ignora."""
    git = shutil.which("git")
    assert git, "esta comprobación necesita git"
    listed = subprocess.run(
        [git, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        check=True,
        timeout=60,
    ).stdout.decode()
    # Lo borrado sin preparar todavía figura en la lista, pero ya no existe.
    return [name for name in listed.split("\0") if name and (ROOT / name).is_file()]


def test_the_old_name_stays_only_where_it_is_needed():
    names = project_files()
    assert "src/videoscriptio/__init__.py" in names
    assert [name for name in names if misplaced(name, (ROOT / name).read_bytes())] == []


def test_the_rule_notices_the_old_name_in_any_form():
    for text in (b"ThunderCup", b"thundercup", b"THUNDERCUP_DIR", b"Thunder Cup", b"thunder-cup"):
        assert misplaced("README.md", text), text
    assert misplaced("src/videoscriptio/thundercup.py", b"")
    assert misplaced("docs/decisiones.md", b"## D23\n## D24\nThunderCup")
    assert misplaced("docs/guia_de_uso.md", "# ThunderCup · Guía\n".encode())
    section = "### Si venías de ThunderCup\n1. Cierra ThunderCup.\n**Otra cosa** ".encode()
    assert not misplaced("docs/guia_de_uso.md", section)
    assert misplaced("docs/guia_de_uso.md", section + b"ThunderCup")
    assert not misplaced("docs/auditoria/informe.md", b"ThunderCup")
