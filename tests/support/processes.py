"""Procesos vivos del equipo, para comprobar que cancelar o cerrar no deja ninguno."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _SNAPSHOT_PROCESSES = 0x2
    _QUERY_LIMITED = 0x1000
    _STILL_ACTIVE = 259
    _INVALID = ctypes.c_void_p(-1).value

    class _Entry(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _kernel.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Entry)]
    _kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Entry)]
    _kernel.OpenProcess.restype = wintypes.HANDLE
    _kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    _kernel.CloseHandle.argtypes = [wintypes.HANDLE]

    def _table() -> dict[int, int]:
        """pid -> pid del padre, de todos los procesos vivos."""
        snapshot = _kernel.CreateToolhelp32Snapshot(_SNAPSHOT_PROCESSES, 0)
        if snapshot in (None, _INVALID):
            return {}
        entry = _Entry()
        entry.dwSize = ctypes.sizeof(_Entry)
        found: dict[int, int] = {}
        more = _kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            found[entry.th32ProcessID] = entry.th32ParentProcessID
            more = _kernel.Process32NextW(snapshot, ctypes.byref(entry))
        _kernel.CloseHandle(snapshot)
        return found

    def is_alive(pid: int) -> bool:
        handle = _kernel.OpenProcess(_QUERY_LIMITED, False, pid)
        if not handle:
            return False  # ya no existe
        code = wintypes.DWORD()
        ok = _kernel.GetExitCodeProcess(handle, ctypes.byref(code))
        _kernel.CloseHandle(handle)
        return bool(ok) and code.value == _STILL_ACTIVE

else:

    def _table() -> dict[int, int]:
        found: dict[int, int] = {}
        for entry in Path("/proc").iterdir():
            if entry.name.isdigit():
                try:
                    state, parent = (entry / "stat").read_text().rsplit(")", 1)[1].split()[:2]
                except OSError:
                    continue
                if state != "Z":  # un proceso terminado que nadie recogió ya no está vivo
                    found[int(entry.name)] = int(parent)
        return found

    def is_alive(pid: int) -> bool:
        return pid in _table()


def descendants(root: int | None = None) -> set[int]:
    """Procesos vivos que cuelgan, directa o indirectamente, de `root` (por omisión, este)."""
    table = _table()
    pending, found = [root or os.getpid()], set()
    while pending:
        parent = pending.pop()
        for pid, owner in table.items():
            if owner == parent and pid not in found:
                found.add(pid)
                pending.append(pid)
    return found


def wait_until_gone(pids: set[int], seconds: float = 5.0) -> set[int]:
    """Espera a que desaparezcan; devuelve los que siguen vivos al terminar el plazo."""
    deadline = time.monotonic() + seconds
    alive = {pid for pid in pids if is_alive(pid)}
    while alive and time.monotonic() < deadline:
        time.sleep(0.05)
        alive = {pid for pid in alive if is_alive(pid)}
    return alive
