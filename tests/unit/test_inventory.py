"""S10: el inventario cubre todo lo que se distribuye, con versión y licencia."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

from packaging.markers import Marker

from tests.unit.test_packaging import load_tool

ROOT = Path(__file__).parents[2]
INVENTORY = ROOT / "docs" / "inventario.md"
WINDOWS = {
    "sys_platform": "win32", "platform_system": "Windows", "os_name": "nt",
    "platform_machine": "AMD64", "implementation_name": "cpython",
}  # fmt: skip


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def distributed_packages() -> dict[str, str]:
    """Lo que viaja en el ejecutable de Windows: lo que cuelga de las dependencias del producto."""
    lock = tomllib.loads((ROOT / "uv.lock").read_text("utf-8"))
    packages: dict[str, list[dict]] = {}
    for package in lock["package"]:
        packages.setdefault(normalize(package["name"]), []).append(package)
    pending, found = ["videoscriptio"], {}
    while pending:
        name = pending.pop()
        if name in found:
            continue
        # Una dependencia puede tener varias versiones según la plataforma; manda la de Windows.
        entries = packages[name]
        package = next(
            (e for e in entries if _applies(e.get("resolution-markers", []))), entries[0]
        )
        found[name] = package.get("version", "")
        for dependency in package.get("dependencies", []):
            marker = dependency.get("marker")
            if marker is None or Marker(marker).evaluate({**WINDOWS, "extra": ""}):
                pending.append(normalize(dependency["name"]))
    found.pop("videoscriptio")
    return found


def _applies(markers: list[str]) -> bool:
    return not markers or any(Marker(m).evaluate({**WINDOWS, "python_full_version": "3.13.2"})
                              for m in markers)  # fmt: skip


def inventory_rows() -> dict[str, tuple[str, str]]:
    """Filas `| nombre | versión | licencia | … |` de las tablas del inventario."""
    rows = {}
    for line in INVENTORY.read_text("utf-8").splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) >= 3 and re.fullmatch(r"[\w.]+", cells[1]):
            rows[normalize(cells[0].strip("`"))] = (cells[1], cells[2])
    return rows


def test_the_inventory_lists_every_distributed_package_with_its_locked_version():
    rows, wanted = inventory_rows(), distributed_packages()
    missing = {name: wanted[name] for name in sorted(wanted) if name not in rows}
    wrong = sorted(f"{n} {rows[n][0]} != {v}" for n, v in wanted.items() if n in rows
                   and rows[n][0] != v)  # fmt: skip
    assert not missing, f"faltan en docs/inventario.md: {missing}"
    assert not wrong, f"versión distinta a uv.lock: {wrong}"


def test_every_listed_package_has_a_license():
    empty = [name for name, (_, license_) in inventory_rows().items() if len(license_) < 3]
    assert not empty


def test_the_inventory_has_no_unfinished_marks():
    text = INVENTORY.read_text("utf-8")
    marks = ("por completar", "pendiente", "TODO", "XXX", "VERSION_FFMPEG")
    assert not [mark for mark in marks if mark in text]


def test_the_inventory_covers_what_is_not_a_python_package():
    text = INVENTORY.read_text("utf-8")
    for needed in ("FFmpeg", "GPL", "Qt", "LGPL", "faster-whisper-small", "MIT", "Vera",
                   "Silero", "pip-audit"):  # fmt: skip
        assert needed in text, needed


def test_the_product_version_is_the_same_everywhere():
    import videoscriptio

    version = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"]
    lock = tomllib.loads((ROOT / "uv.lock").read_text("utf-8"))["package"]
    locked = next(package["version"] for package in lock if package["name"] == "videoscriptio")
    assert videoscriptio.__version__ == version == locked
    assert f"VideoScriptio {version}" in INVENTORY.read_text("utf-8")
    assert f"versión {version}" in (ROOT / "docs" / "guia_de_uso.md").read_text("utf-8")
    assert load_tool("build").zip_path().name == f"VideoScriptio-{version}-win64.zip"


def test_every_accepted_audit_finding_is_explained_in_the_inventory():
    accepted = load_tool("audit").ACCEPTED
    text = INVENTORY.read_text("utf-8")
    assert accepted, "si ya no hay hallazgos aceptados, quita esta comprobación"
    assert all(identifier in text for identifier in accepted)
    assert all(finding.expires.isoformat() in text for finding in accepted.values())
