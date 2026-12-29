"""El sonido sale por la salida predeterminada de Windows, aunque cambie con el programa abierto.

`QAudioOutput` toma la salida predeterminada solo al crearse (y `setDevice` con un dispositivo nulo
la resuelve en ese momento): no la sigue. Quien conectaba unos audífonos con el video abierto
seguía oyendo por los parlantes. `AudioRoute` la vuelve a leer cuando Qt avisa que las salidas
cambiaron y cada vez que se va a reproducir.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from PySide6.QtCore import QByteArray, QObject, Signal
from PySide6.QtMultimedia import QAudioDevice, QMediaDevices


class AudioDevice(Protocol):
    def id(self) -> QByteArray | bytes: ...

    def isNull(self) -> bool: ...


class AudioSink(Protocol):
    """Lo que se necesita de `QAudioOutput`: qué salida usa y cambiarla."""

    def device(self) -> AudioDevice: ...

    def setDevice(self, device: QAudioDevice) -> None: ...


class AudioDevices(Protocol):
    """Las salidas del sistema."""

    def default_output(self) -> QAudioDevice: ...

    def connect_changed(self, slot: Callable[[], None]) -> None:
        """Avisa cuando se conecta, quita o cambia alguna salida."""
        ...


class SystemAudioDevices(QObject):
    changed = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        # Sin una instancia viva Qt no avisa de los cambios.
        self._media = QMediaDevices(self)
        self._media.audioOutputsChanged.connect(self.changed)

    def default_output(self) -> QAudioDevice:
        return QMediaDevices.defaultAudioOutput()

    def connect_changed(self, slot: Callable[[], None]) -> None:
        self.changed.connect(slot)


class AudioRoute(QObject):
    """Mantiene la salida de audio apuntando a la predeterminada. No toca volumen ni posición."""

    def __init__(
        self, output: AudioSink, devices: AudioDevices, parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._output = output
        self._devices = devices
        devices.connect_changed(self.follow_default)
        self.follow_default()

    def follow_default(self) -> None:
        wanted = self._devices.default_output()
        if wanted.isNull():  # sin salidas: el video sigue, sin sonido y sin error
            return
        if _key(self._output.device()) != _key(wanted):
            self._output.setDevice(wanted)


def _key(device: AudioDevice) -> bytes:
    return bytes(QByteArray(device.id()).data())
