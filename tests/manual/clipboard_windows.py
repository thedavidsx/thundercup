"""Comprobación a mano, solo en Windows: usa el portapapeles real del equipo y lo deja vacío.

No entra en la suite (el nombre no empieza con «test_») para no pisar lo que la persona tenga
copiado. Se corre cuando se quiera, con el archivo como destino de pytest:

    uv run --no-sync pytest -q -rs tests/manual/clipboard_windows.py

Comprueba dos cosas: que el texto y las tres marcas llegan a Windows, y que el historial de
Windows (lo que muestra Win+V) no lista la copia. La segunda se salta si el historial está
apagado. No lo enciende ni muestra lo que haya en él: solo busca sus dos textos de prueba.
"""

from __future__ import annotations

import ctypes
import subprocess
import sys
import uuid
from ctypes import wintypes
from pathlib import Path

import pytest
from PySide6.QtGui import QGuiApplication

from videoscriptio.presentation.components.copy_for_ai import CopyForAi

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="el portapapeles es de Windows")

CF_UNICODETEXT = 13
MARKS = (
    "ExcludeClipboardContentFromMonitorProcessing",
    "CanIncludeInClipboardHistory",
    "CanUploadToCloudClipboard",
)
POWERSHELL = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
# Lee el historial con la API de Windows y dice solo cuáles de los textos buscados están. El
# texto de control se borra del historial al encontrarlo.
HISTORY = r"""
param([string]$control, [string]$private)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$package = 'Windows.ApplicationModel.DataTransfer'
$clip = [Windows.ApplicationModel.DataTransfer.Clipboard, $package, ContentType=WindowsRuntime]
if (-not $clip::IsHistoryEnabled()) { 'apagado'; exit }
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
function Wait-Operation($operation, $type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
    [void]$task.Wait(30000)
    $task.Result
}
$history = Wait-Operation ($clip::GetHistoryItemsAsync()) `
    ([Windows.ApplicationModel.DataTransfer.ClipboardHistoryItemsResult])
"estado=$($history.Status)"
foreach ($item in $history.Items) {
    if (-not $item.Content.Contains('Text')) { continue }
    $text = Wait-Operation ($item.Content.GetTextAsync()) ([string])
    if ($text.Contains($private)) { 'privado' }
    if ($text.Contains($control)) { 'control'; [void]$clip::DeleteItemFromHistory($item) }
}
"""


def clipboard_bytes(format_id: int, length: int | None = None) -> bytes | None:
    """Lo que hay en el portapapeles de Windows con ese formato, o nada."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = wintypes.HANDLE
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalSize.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalSize.restype = ctypes.c_size_t
    assert user32.OpenClipboard(None), "otro programa tiene el portapapeles ocupado"
    try:
        handle = user32.GetClipboardData(format_id)
        if not handle:
            return None
        pointer = kernel32.GlobalLock(handle)
        try:
            return ctypes.string_at(pointer, length or kernel32.GlobalSize(handle))
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def copy_for_ai(qtbot, text: str) -> None:
    component = CopyForAi(lambda: text)
    qtbot.addWidget(component)
    component.copy_now()


@pytest.fixture(autouse=True)
def clean_clipboard(qapp):
    yield
    QGuiApplication.clipboard().clear()


def test_the_text_and_the_three_marks_reach_windows(qtbot):
    text = f"videoscriptio-privado-{uuid.uuid4().hex} Año ñandú.\n\n[00:00] Segunda línea."
    copy_for_ai(qtbot, text)
    qtbot.wait(500)
    register = ctypes.WinDLL("user32").RegisterClipboardFormatW
    for mark in MARKS:
        assert clipboard_bytes(register(mark), 4) == b"\x00\x00\x00\x00", mark
    plain = clipboard_bytes(CF_UNICODETEXT)
    assert plain is not None, "sin texto plano no se puede pegar"
    pasted = plain.decode("utf-16-le").split("\x00", 1)[0]
    assert pasted.replace("\r\n", "\n") == text


def test_windows_history_does_not_list_the_copy(qtbot, tmp_path: Path):
    script = tmp_path / "historial.ps1"
    script.write_text(HISTORY, "utf-8-sig")
    control = f"videoscriptio-control-{uuid.uuid4().hex}"
    private = f"videoscriptio-privado-{uuid.uuid4().hex}"
    QGuiApplication.clipboard().setText(control)  # copia corriente: esta sí debe quedar
    qtbot.wait(2000)  # Qt entrega los datos cuando Windows los pide: hay que atender eventos
    copy_for_ai(qtbot, private)
    qtbot.wait(3000)
    process = subprocess.Popen(
        [POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-File", str(script), control, private],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )  # fmt: skip
    qtbot.waitUntil(lambda: process.poll() is not None, timeout=90_000)
    output, errors = process.communicate()
    found = output.split()
    if "apagado" in found:
        pytest.skip("el historial del portapapeles está apagado en este equipo")
    assert process.returncode == 0, errors
    assert "estado=Success" in found, found
    assert "control" in found, "el historial no muestra ni la copia corriente: no prueba nada"
    assert "privado" not in found
