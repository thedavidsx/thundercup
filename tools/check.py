"""Todas las comprobaciones del proyecto, en orden. Sale con error si falla alguna.

uv run python tools/check.py            completa
uv run python tools/check.py --rapido   sin auditoría de dependencias (no usa red)
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parents[1]
PATHS = ["src", "tests", "tools"]


def python(*arguments: str) -> list[str]:
    return [sys.executable, "-m", *arguments]


def main() -> int:
    lint = "import sys; from importlinter.cli import lint_imports; sys.exit(lint_imports())"
    steps: dict[str, list[str]] = {
        "ruff": python("ruff", "check", *PATHS),
        "formato": python("ruff", "format", "--check", *PATHS),
        "tipos (Windows)": python("mypy", "--platform", "win32", "src"),
        "tipos (Linux)": python("mypy", "--platform", "linux", "src"),
        "arquitectura": [sys.executable, "-c", lint],
        "bandit": python("bandit", "-q", "-c", "pyproject.toml", "-r", "src"),
        "pruebas": python("pytest", "-q", "--cov=videoscriptio", "--cov-report=term-missing"),
    }
    if "--rapido" not in sys.argv:
        steps["pip-audit"] = [sys.executable, str(ROOT / "tools" / "audit.py")]
    failed = []
    for name, command in steps.items():
        print(f"\n== {name}", flush=True)
        start = time.monotonic()
        code = subprocess.run(command, cwd=ROOT, check=False).returncode
        print(f"-- {name}: {'ok' if code == 0 else 'FALLÓ'} ({time.monotonic() - start:.1f} s)")
        if code:
            failed.append(name)
    print("\nTodo en orden." if not failed else f"\nFallaron: {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
