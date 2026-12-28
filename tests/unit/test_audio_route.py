"""El sonido sigue la salida predeterminada de Windows mientras la aplicación está abierta."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtMultimedia import QAudioDevice, QAudioOutput, QMediaDevices

from videoscriptio.domain.media import Media
from videoscriptio.presentation.components.audio_route import AudioRoute
from videoscriptio.presentation.components.player import VideoPlayer


class Device:
    def __init__(self, name: str) -> None:
        self.name = name

    def id(self) -> bytes:
        return self.name.encode()

    def isNull(self) -> bool:  # noqa: N802
        return not self.name


NONE = Device("")
SPEAKERS = Device("parlantes")
HEADPHONES = Device("audifonos")
MONITOR = Device("monitor")


class Output:
    def __init__(self, device: Device) -> None:
        self._device = device
        self.changes: list[str] = []

    def device(self) -> Device:
        return self._device

    def setDevice(self, device: Device) -> None:  # noqa: N802
        self._device = device
        self.changes.append(device.name)


class Devices(QObject):
    changed = Signal()

    def __init__(self, default: Device) -> None:
        super().__init__()
        self.default = default

    def default_output(self) -> Device:
        return self.default

    def connect_changed(self, slot) -> None:
        self.changed.connect(slot)


def route(default: Device = SPEAKERS) -> tuple[AudioRoute, Output, Devices]:
    devices = Devices(default)
    output = Output(default)
    return AudioRoute(output, devices), output, devices


def test_it_starts_on_the_default_output():
    _route, output, _devices = route()
    other = Output(MONITOR)
    AudioRoute(other, Devices(HEADPHONES))
    assert output.device() is SPEAKERS
    assert other.device() is HEADPHONES


def test_connecting_headphones_that_become_the_default_moves_the_sound():
    _route, output, devices = route(SPEAKERS)
    devices.default = HEADPHONES
    devices.changed.emit()
    assert output.device() is HEADPHONES
    assert output.changes == ["audifonos"]


def test_removing_the_headphones_goes_back_to_the_speakers():
    _route, output, devices = route(HEADPHONES)
    devices.default = SPEAKERS
    devices.changed.emit()
    assert output.device() is SPEAKERS


def test_a_new_default_without_any_notice_is_picked_up_when_asked():
    """Cambiar la predeterminada sin conectar ni quitar equipos: se comprueba al reproducir."""
    audio_route, output, devices = route(SPEAKERS)
    devices.default = HEADPHONES  # nadie avisó
    assert output.device() is SPEAKERS
    audio_route.follow_default()
    assert output.device() is HEADPHONES


def test_connecting_another_device_that_is_not_the_default_changes_nothing():
    _route, output, devices = route(SPEAKERS)
    devices.changed.emit()  # se conectó un monitor, pero la predeterminada es la misma
    assert output.changes == []


def test_without_outputs_it_keeps_going_without_error_and_recovers_when_one_appears():
    audio_route, output, devices = route(SPEAKERS)
    devices.default = NONE
    devices.changed.emit()
    audio_route.follow_default()
    assert output.changes == []
    devices.default = HEADPHONES
    devices.changed.emit()
    assert output.device() is HEADPHONES


def test_it_does_not_reassign_the_same_device_again_and_again():
    audio_route, output, devices = route(SPEAKERS)
    devices.default = HEADPHONES
    for _ in range(5):
        audio_route.follow_default()
    devices.changed.emit()
    assert output.changes == ["audifonos"]


# --- con el reproductor real


class RealDevices(QObject):
    """Las salidas verdaderas de este equipo, con el aviso a mano."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.choice = QMediaDevices.defaultAudioOutput()

    def default_output(self):
        return self.choice

    def connect_changed(self, slot) -> None:
        self.changed.connect(slot)


def two_outputs():
    outputs = QMediaDevices.audioOutputs()
    if len(outputs) < 2:
        pytest.skip("este equipo tiene menos de dos salidas de audio")
    return outputs[0], outputs[1]


def test_a_real_audio_output_does_not_follow_the_default_by_itself(qapp):
    """Causa: `QAudioOutput` toma la salida al crearse y se queda con ella."""
    first, second = two_outputs()
    output = QAudioOutput(first)
    assert bytes(output.device().id()) == bytes(first.id())
    qapp.processEvents()
    output.setDevice(second)
    qapp.processEvents()
    assert bytes(output.device().id()) == bytes(second.id())
    # Un dispositivo nulo se resuelve ahora mismo a la predeterminada y se queda con ella.
    output.setDevice(QAudioDevice())
    assert bytes(output.device().id()) == bytes(QMediaDevices.defaultAudioOutput().id())


def test_the_player_moves_to_the_new_default_and_keeps_volume_and_position(qapp, scenes_video):
    first, second = two_outputs()
    devices = RealDevices()
    devices.choice = first
    player = VideoPlayer(devices=devices)
    media = Media("a", scenes_video.name, str(scenes_video), 30_000, 320, 240, 0, True)
    player.load(media)
    player._audio.setVolume(0.4)
    player.seek(12_000)
    for _ in range(20):
        qapp.processEvents()
    position = player.position_ms
    assert bytes(player._audio.device().id()) == bytes(first.id())
    devices.choice = second
    devices.changed.emit()
    assert bytes(player._audio.device().id()) == bytes(second.id())
    assert player._audio.volume() == pytest.approx(0.4)
    assert player.position_ms == position
    # Sin aviso: al reproducir se vuelve a comprobar.
    devices.choice = first
    player.toggle()
    assert bytes(player._audio.device().id()) == bytes(first.id())
    assert player._audio.volume() == pytest.approx(0.4)
    assert player.position_ms >= position
    player.unload()
