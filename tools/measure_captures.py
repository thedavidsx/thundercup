"""Mide un método de captura sobre un video y lo compara con tiempos conocidos.

uv run python tools/measure_captures.py VIDEO --esperado 0,10000,20000 [--metodo visual]

Todo lo que necesita guardar va en una carpeta temporal: nunca crea ni cambia la carpeta de datos de
la persona.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from videoscriptio.application.ports.jobs import Progress, Stage
from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.bootstrap.composition import build_use_cases
from videoscriptio.bootstrap.settings import load_settings
from videoscriptio.domain.options import CaptureMethod, ExtractionOptions


def peak_memory_mb() -> int:
    """Memoria máxima de este proceso (no la de FFmpeg), en MB."""
    if sys.platform != "win32":
        # `VmHWM` es solo de este proceso; `ru_maxrss` hereda el máximo del que lo lanzó.
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmHWM:"):
                return int(line.split()[1]) // 1024  # viene en KB
        return 0

    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    psapi.GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(Counters),
        wintypes.DWORD,
    ]
    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    if not psapi.GetProcessMemoryInfo(
        kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb
    ):
        return 0
    return counters.PeakWorkingSetSize // (1024 * 1024)


class Clock:
    def __init__(self) -> None:
        self.stages: dict[Stage, float] = {}
        self._last = (None, time.monotonic())

    def report(self, progress: Progress) -> None:
        now = time.monotonic()
        stage, since = self._last
        if stage is not None:
            self.stages[stage] = self.stages.get(stage, 0) + now - since
        self._last = (progress.stage, now)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("video", type=Path)
    parser.add_argument("--esperado", default="")
    parser.add_argument("--metodo", default="visual", type=CaptureMethod)
    parser.add_argument("--intervalo", default=15_000, type=int)
    parser.add_argument("--tolerancia", default=1000, type=int)
    options = parser.parse_args()
    clock = Clock()
    with tempfile.TemporaryDirectory() as folder:
        use_cases = build_use_cases(replace(load_settings(), data_dir=Path(folder)))
        media = use_cases.open_video.execute(str(options.video.resolve()))
        workspace = use_cases.workspaces.create()
        try:
            result = use_cases.process_video.execute(
                media,
                ExtractionOptions(
                    transcribe=False, method=options.metodo, interval_ms=options.intervalo
                ),
                workspace,
                clock,
                CancellationSource(),
            )
        finally:
            workspace.discard()  # suelta su candado antes de borrar la carpeta temporal
    found = [capture.time_ms for capture in result.captures]
    expected = [int(text) for text in options.esperado.split(",") if text]
    missed = [e for e in expected if not any(0 <= f - e <= options.tolerancia for f in found)]
    extra = [f for f in found if not any(0 <= f - e <= options.tolerancia for e in expected)]
    print(f"duración {media.duration_ms / 1000:.0f} s · {media.width}×{media.height}")
    print(f"encontradas {len(found)}: {found}")
    if expected:
        print(f"omitidas {missed} · de más {extra}")
    print({stage.value: f"{seconds:.1f} s" for stage, seconds in clock.stages.items()})
    print(f"RAM máxima {peak_memory_mb()} MB")


if __name__ == "__main__":
    main()
