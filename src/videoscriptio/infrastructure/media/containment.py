"""S04: que un proceso auxiliar no sobreviva al programa ni acapare la memoria.

Windows: un Job Object por proceso, con tope de memoria y cierre al soltarse. Si VideoScriptio
cae, el sistema cierra el Job y con él al auxiliar y a sus hijos.
Linux (desarrollo): tope de memoria con prlimit. No hay cierre automático si el padre cae.

Esto limita recursos y vida del proceso; no restringe a qué archivos accede. No es un sandbox.
"""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable


def _nothing() -> None:
    return None


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _KILL_ON_CLOSE = 0x2000
    _PROCESS_MEMORY = 0x0100
    _EXTENDED_LIMITS = 9
    _SET_QUOTA_AND_TERMINATE = 0x0101

    class _BasicLimits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _BasicLimits),
            ("IoInfo", ctypes.c_uint64 * 6),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel.CreateJobObjectW.restype = wintypes.HANDLE
    _kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    _kernel.SetInformationJobObject.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
    ]  # fmt: skip
    _kernel.OpenProcess.restype = wintypes.HANDLE
    _kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    _kernel.CloseHandle.argtypes = [wintypes.HANDLE]

    def contain(pid: int, max_memory: int) -> Callable[[], None]:
        """Devuelve cómo soltar el Job; al soltarlo termina todo lo que siga vivo dentro.

        Soltarlo es también la forma de matar a un proceso con sus hijos.
        """
        job = _kernel.CreateJobObjectW(None, None)
        if not job:
            return _nothing
        limits = _ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = _KILL_ON_CLOSE | _PROCESS_MEMORY
        limits.ProcessMemoryLimit = max_memory
        process = _kernel.OpenProcess(_SET_QUOTA_AND_TERMINATE, False, pid)
        contained = (
            bool(process)
            and _kernel.SetInformationJobObject(
                job, _EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits)
            )
            and _kernel.AssignProcessToJobObject(job, process)
        )
        if process:
            _kernel.CloseHandle(process)
        if not contained:
            _kernel.CloseHandle(job)
            return _nothing

        lock = threading.Lock()
        open_job = True

        def release() -> None:
            """Cierra el Job una sola vez; lo pueden pedir el vigilante y quien lanzó."""
            nonlocal open_job
            with lock:
                if open_job:
                    open_job = False
                    _kernel.CloseHandle(job)

        return release

else:
    import contextlib
    import resource

    def contain(pid: int, max_memory: int) -> Callable[[], None]:
        """Acota la memoria direccionable. Un proceso que ya terminó no es un error."""
        if sys.platform == "linux":
            with contextlib.suppress(OSError):
                resource.prlimit(pid, resource.RLIMIT_AS, (max_memory, max_memory))
        return _nothing
