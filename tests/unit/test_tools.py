"""Las herramientas de medición corren en Windows y en Linux, no solo donde se escribieron."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

TOOL = Path(__file__).parents[2] / "tools" / "measure_captures.py"


def load_tool():
    spec = importlib.util.spec_from_file_location("measure_captures", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_measuring_tool_imports_and_reports_memory_on_this_system():
    megabytes = load_tool().peak_memory_mb()
    assert 20 < megabytes < 64_000  # un proceso con Qt y OpenCV cargados no cabe en menos


@pytest.mark.parametrize(
    ("status", "megabytes"),
    [
        ("Name:\tpython\nVmPeak:\t  900000 kB\nVmHWM:\t  209920 kB\nVmRSS:\t  1024 kB\n", 205),
        ("Name:\tpython\nVmPeak:\t  900000 kB\n", 0),  # sin el dato no se inventa una cifra
    ],
)
def test_on_linux_the_memory_is_the_high_water_mark_of_this_process(monkeypatch, status, megabytes):
    tool = load_tool()
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(Path, "read_text", lambda self, *args, **kwargs: status)
    assert tool.peak_memory_mb() == megabytes


# El padre ocupa 600 MB y, sin soltarlos, lanza al hijo que se mide.
PARENT = """
import subprocess, sys
held = b"x" * (600 * 1024 * 1024)
child = [sys.executable, "-c", sys.argv[1], sys.argv[2]]
sys.exit(subprocess.run(child, timeout=120).returncode)
"""
CHILD = """
import sys
sys.path.insert(0, sys.argv[1])
from measure_captures import peak_memory_mb
print(peak_memory_mb())
"""


@pytest.mark.skipif(sys.platform == "win32", reason="Windows no hereda el máximo del padre")
def test_a_child_reports_its_own_memory_and_not_the_one_of_its_parent():
    done = subprocess.run(
        [sys.executable, "-c", PARENT, CHILD, str(TOOL.parent)],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    peak = int(done.stdout)
    assert 0 < peak < 400, f"memoria máxima del hijo: {peak} MB"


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
