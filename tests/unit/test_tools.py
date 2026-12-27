"""Las herramientas de medición corren en Windows y en Linux, no solo donde se escribieron."""

import importlib.util
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).parents[2] / "tools" / "measure_captures.py"


def load_tool():
    spec = importlib.util.spec_from_file_location("measure_captures", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_measuring_tool_imports_and_reports_memory_on_this_system():
    megabytes = load_tool().peak_memory_mb()
    assert 20 < megabytes < 64_000  # un proceso con Qt y OpenCV cargados no cabe en menos


def test_the_measuring_tool_starts():
    result = subprocess.run(
        [sys.executable, str(TOOL), "--help"],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "--esperado" in result.stdout
