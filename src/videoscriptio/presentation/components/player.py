"""Reproductor. Recibe solo videos que ya pasaron la validación de origen."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QRectF, QSize, QSizeF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoFrame, QVideoSink
from PySide6.QtWidgets import QSizePolicy, QWidget

from videoscriptio.domain.media import Media
from videoscriptio.domain.timeline import format_clock
from videoscriptio.presentation.components.audio_route import (
    AudioDevices,
    AudioRoute,
    SystemAudioDevices,
)
from videoscriptio.presentation.themes import tokens
from videoscriptio.presentation.themes.active import current

STEP_MS = 5000


class VideoPlayer(QObject):
    position_changed = Signal(int)
    playing_changed = Signal(bool)
    failed = Signal()

    def __init__(self, parent: QObject | None = None, devices: AudioDevices | None = None) -> None:
        super().__init__(parent)
        self.sink = QVideoSink(self)
        self._player = QMediaPlayer(self)
        self._audio = QAudioOutput(self)
        self._player.setAudioOutput(self._audio)
        self._route = AudioRoute(self._audio, devices or SystemAudioDevices(self), self)
        self._player.setVideoSink(self.sink)
        self._player.positionChanged.connect(self._moved)
        self._player.playbackStateChanged.connect(
            lambda _state: self.playing_changed.emit(self.playing)
        )
        self._player.errorOccurred.connect(lambda _error, _text: self.failed.emit())
        self.media: Media | None = None

    @property
    def playing(self) -> bool:
        return self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    @property
    def position_ms(self) -> int:
        return self.media.clamp(self._player.position()) if self.media else 0

    @property
    def clock(self) -> str:
        if self.media is None:
            return ""
        long = self.media.duration_ms >= 3_600_000
        total = format_clock(self.media.duration_ms, long=long)
        return f"{format_clock(self.position_ms, long=long)} / {total}"

    def load(self, media: Media) -> None:
        self._player.stop()
        self.media = media
        self._route.follow_default()
        self._player.setSource(QUrl.fromLocalFile(media.source))
        self._player.pause()  # muestra el primer cuadro sin reproducir
        self.position_changed.emit(0)

    def unload(self) -> None:
        self._player.stop()
        self._player.setSource(QUrl())
        self.media = None

    def toggle(self) -> None:
        if self.media is None:
            return
        if self.playing:
            self._player.pause()
            return
        if self.position_ms >= self.media.duration_ms - 50:
            self._player.setPosition(0)
        # La predeterminada pudo cambiar sin que se conectara ni quitara nada.
        self._route.follow_default()
        self._player.play()

    def pause(self) -> None:
        self._player.pause()

    def seek(self, position_ms: int) -> None:
        if self.media:
            self._player.setPosition(self.media.clamp(position_ms))

    def step(self, delta_ms: int) -> None:
        self.seek(self.position_ms + delta_ms)

    def _moved(self, _position: int) -> None:
        self.position_changed.emit(self.position_ms)


class VideoSurface(QWidget):
    """Dibuja el cuadro actual sin deformarlo, con bandas oscuras si hace falta."""

    def __init__(self, player: VideoPlayer, *, ratio: float, badge: bool = False) -> None:
        super().__init__()
        self._player = player
        self._ratio = ratio
        self._badge = badge
        self._frame = QVideoFrame()
        self.round_bottom = True
        self.max_height = 420
        self.setMinimumHeight(180)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Vista previa del video")
        self.setAccessibleDescription("Espacio reproduce o pausa. Flechas: cinco segundos.")
        player.sink.videoFrameChanged.connect(self._show)
        player.position_changed.connect(lambda _ms: self.update())

    def sizeHint(self) -> QSize:
        return QSize(640, round(640 / self._ratio))

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return min(round(width / self._ratio), self.max_height)

    def _show(self, frame: QVideoFrame) -> None:
        if frame.isValid():
            self._frame = frame
            self.update()

    def clear(self) -> None:
        self._frame = QVideoFrame()
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        area = QRectF(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(area, tokens.RADIUS_CARD, tokens.RADIUS_CARD)
        if not self.round_bottom:
            square = QPainterPath()
            square.addRect(area.adjusted(0, tokens.RADIUS_CARD, 0, 0))
            shape = shape.united(square)
        painter.setClipPath(shape)
        theme = current()
        painter.fillRect(area, QColor(theme.player))
        if self._frame.isValid():
            options = QVideoFrame.PaintOptions()
            options.aspectRatioMode = Qt.AspectRatioMode.IgnoreAspectRatio
            self._frame.paint(painter, self._fitted(area), options)
        if self._badge and self._player.media:
            self._paint_badge(painter)
        if self.hasFocus():
            painter.setClipping(False)
            painter.setPen(QPen(QColor(theme.focus), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(area.adjusted(1, 1, -1, -1), 15, 15)

    def _fitted(self, area: QRectF) -> QRectF:
        media = self._player.media
        if media is None:
            return area
        size = QSizeF(media.width, media.height).scaled(
            area.size(), Qt.AspectRatioMode.KeepAspectRatio
        )
        fitted = QRectF(0, 0, size.width(), size.height())
        fitted.moveCenter(area.center())
        return fitted

    def _paint_badge(self, painter: QPainter) -> None:
        font = painter.font()
        font.setFamilies(tokens.MONO)
        font.setPixelSize(tokens.META_PX)
        painter.setFont(font)
        text = self._player.clock
        width = painter.fontMetrics().horizontalAdvance(text) + 16
        box = QRectF(20, self.height() - 46, width, 26)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(current().badge))
        painter.drawRoundedRect(box, 5, 5)
        painter.setPen(QColor(current().on_badge))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._player.toggle()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        actions: dict[Qt.Key, Callable[[], None]] = {
            Qt.Key.Key_Space: self._player.toggle,
            Qt.Key.Key_Left: lambda: self._player.step(-STEP_MS),
            Qt.Key.Key_Right: lambda: self._player.step(STEP_MS),
        }
        action = actions.get(Qt.Key(event.key()))
        if action:
            action()
        else:
            super().keyPressEvent(event)
