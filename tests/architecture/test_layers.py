"""Límites entre capas. Import Linter cubre los imports; aquí van las llamadas y el arranque."""

from __future__ import annotations

import ast
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
PACKAGE = ROOT / "src" / "videoscriptio"
CORE = [*(PACKAGE / "domain").rglob("*.py"), *(PACKAGE / "application").rglob("*.py")]
WRITING_CALLS = {
    "open", "write_text", "write_bytes", "unlink", "mkdir", "rename", "touch", "exec", "eval",
    "__import__",
}  # fmt: skip
PROCESS_MODULES = {"infrastructure/media/process.py"}


def minimal_environment(cwd: Path) -> dict[str, str]:
    """Entorno mínimo y aislado. En Windows Python no arranca sin SYSTEMROOT."""
    kept = {key: os.environ[key] for key in ("SYSTEMROOT", "SYSTEMDRIVE") if key in os.environ}
    return {**kept, "PYTHONPATH": str(cwd / "src"), "PATH": "", "PYTHONUTF8": "1"}


def lint_imports(cwd: Path) -> subprocess.CompletedProcess[str]:
    script = "import sys; from importlinter.cli import lint_imports; sys.exit(lint_imports())"
    return subprocess.run(
        [sys.executable, "-c", script],
        cwd=cwd,
        env=minimal_environment(cwd),
        capture_output=True,
        encoding="utf8",
        timeout=120,
    )


def test_the_isolated_environment_keeps_what_windows_needs_to_start_python(monkeypatch):
    monkeypatch.setenv("SYSTEMROOT", "C:\\Windows")
    monkeypatch.setenv("CLAVE_PRIVADA", "secreto")
    environment = minimal_environment(ROOT)
    assert environment["SYSTEMROOT"] == "C:\\Windows"
    assert environment["PATH"] == ""
    assert "CLAVE_PRIVADA" not in environment


def test_import_contracts_hold():
    result = lint_imports(ROOT)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    ("module", "forbidden"),
    [
        ("domain/timeline.py", "import videoscriptio.application.ports.media"),
        ("application/video/open_video.py", "import PySide6.QtCore"),
        ("application/video/open_video.py", "import subprocess"),
        ("presentation/viewmodels/session.py", "import videoscriptio.infrastructure.media.process"),
        ("infrastructure/media/limits.py", "import videoscriptio.bootstrap.settings"),
    ],
)
def test_the_checker_detects_a_violation(tmp_path, module, forbidden):
    """La infracción vive en una copia temporal; el árbol real no se toca."""
    shutil.copytree(ROOT / "src", tmp_path / "src")
    shutil.copy(ROOT / "pyproject.toml", tmp_path)
    target = tmp_path / "src" / "videoscriptio" / module
    target.write_text(f"{target.read_text('utf8')}\n{forbidden}\n", "utf8")
    result = lint_imports(tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "BROKEN" in result.stdout


@pytest.mark.parametrize("path", CORE, ids=lambda path: path.relative_to(PACKAGE).as_posix())
def test_the_core_performs_no_io(path):
    for node in ast.walk(ast.parse(path.read_text("utf8"))):
        if isinstance(node, ast.Call):
            name = getattr(node.func, "id", getattr(node.func, "attr", ""))
            assert name not in WRITING_CALLS, f"{path.name}:{node.lineno} llama a {name}"


def test_only_one_module_launches_processes():
    users = {
        path.relative_to(PACKAGE).as_posix()
        for path in PACKAGE.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text("utf8")))
        if (isinstance(node, ast.Import) and any(a.name == "subprocess" for a in node.names))
        or (isinstance(node, ast.ImportFrom) and node.module == "subprocess")
        or (isinstance(node, ast.keyword) and node.arg == "shell")
    }
    assert users == PROCESS_MODULES


def test_only_one_module_uses_the_network():
    network = {"urllib", "http", "socket", "ssl", "requests", "httpx", "huggingface_hub"}
    users = set()
    for path in PACKAGE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text("utf8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            names += [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            if {name.split(".")[0] for name in names} & network:
                users.add(path.relative_to(PACKAGE).as_posix())
    assert users == {"infrastructure/transcription/download.py"}


def test_the_core_imports_without_qt_or_engines():
    modules = sorted(
        ".".join(path.relative_to(ROOT / "src").with_suffix("").parts) for path in CORE
    )
    code = (
        f"import importlib, sys\nfor m in {modules!r}: importlib.import_module(m)\n"
        "bad = {'PySide6','cv2','faster_whisper','reportlab','numpy','subprocess'}"
        " & set(sys.modules)\n"
        "assert not bad, bad\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0, result.stderr
