"""Miniaturas con hora e inclusión. Se cargan al dibujarse y se guardan en un caché acotado."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import (
    QAbstractListModel,
    QModelIndex,
    QPersistentModelIndex,
    QRect,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPixmapCache,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QFrame,
    QListView,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
)

from videoscriptio.domain.captures import Capture
from videoscriptio.domain.timeline import format_clock
from videoscriptio.presentation.components.form import BOX, paint_check
from videoscriptio.presentation.themes import tokens
from videoscriptio.presentation.themes.active import current

Index = QModelIndex | QPersistentModelIndex
CAPTURE = Qt.ItemDataRole.UserRole
CACHE_KB = 64 * 1024
RATIO = 1.75
GAP = 14
RING = 6


class CaptureModel(QAbstractListModel):
    def __init__(self, thumbnail_path: Callable[[Capture], str]) -> None:
        super().__init__()
        self._path = thumbnail_path
        self._captures: tuple[Capture, ...] = ()
        self.current: str | None = None
        self.long_times = False

    def show(self, captures: tuple[Capture, ...]) -> None:
        same = [c.id for c in captures] == [c.id for c in self._captures]
        if same:
            self._captures = captures
            if captures:
                self.dataChanged.emit(self.index(0), self.index(len(captures) - 1))
            return
        self.beginResetModel()
        self._captures = captures
        self.endResetModel()

    def set_current(self, capture_id: str | None) -> QModelIndex:
        self.current = capture_id
        if self._captures:
            self.dataChanged.emit(self.index(0), self.index(len(self._captures) - 1))
        for row, capture in enumerate(self._captures):
            if capture.id == capture_id:
                return self.index(row)
        return QModelIndex()

    def rowCount(self, parent: Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._captures)

    def data(self, index: Index, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if not index.isValid():
            return None
        capture = self._captures[index.row()]
        if role == CAPTURE:
            return capture
        if role == Qt.ItemDataRole.CheckStateRole:
            return Qt.CheckState.Checked if capture.included else Qt.CheckState.Unchecked
        if role == Qt.ItemDataRole.AccessibleTextRole:
            state = "incluida" if capture.included else "excluida"
            return f"Captura {self.stamp(capture)}, {state}"
        return None

    def stamp(self, capture: Capture) -> str:
        return format_clock(capture.time_ms, long=self.long_times)

    def thumbnail(self, capture: Capture) -> QPixmap:
        path = self._path(capture)
        found = QPixmap()
        if not path or QPixmapCache.find(path, found):
            return found
        found = QPixmap(path)
        QPixmapCache.insert(path, found)
        return found


class CaptureDelegate(QStyledItemDelegate):
    """La casilla incluye o excluye. El borde azul indica la posición del video."""

    @staticmethod
    def picture(cell: QRect) -> QRect:
        return cell.adjusted(RING, RING, -RING, -RING)

    @classmethod
    def check_box(cls, cell: QRect) -> QRectF:
        picture = cls.picture(cell)
        return QRectF(picture.right() - BOX - 9, picture.top() + 8, BOX, BOX)

    def sizeHint(self, option: QStyleOptionViewItem, index: Index) -> QSize:
        view = option.widget
        return view.gridSize() if isinstance(view, QListView) else QSize(200, 120)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: Index) -> None:
        model, capture = index.model(), index.data(CAPTURE)
        if not isinstance(capture, Capture) or not isinstance(model, CaptureModel):
            return
        cell: QRect = option.rect
        state: QStyle.StateFlag = option.state
        area = QRectF(self.picture(cell))
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        shape = QPainterPath()
        shape.addRoundedRect(area, 10, 10)
        painter.save()
        painter.setClipPath(shape)
        theme = current()
        painter.fillRect(area, QColor(theme.player if capture.included else theme.surface))
        painter.setOpacity(1.0 if capture.included else 0.55)
        image = model.thumbnail(capture)
        if not image.isNull():
            size = image.size().scaled(area.size().toSize(), Qt.AspectRatioMode.KeepAspectRatio)
            target = QRectF(0, 0, size.width(), size.height())
            target.moveCenter(area.center())
            painter.drawPixmap(target, image, QRectF(image.rect()))
        painter.restore()
        if capture.id == model.current:
            painter.setPen(QPen(QColor(theme.action), 3))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(area.adjusted(-4, -4, 4, 4), 13, 13)
        if state & QStyle.StateFlag.State_HasFocus:
            painter.setPen(QPen(QColor(theme.focus), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(area.adjusted(1, 1, -1, -1), 10, 10)
        paint_check(painter, self.check_box(cell), capture.included, True)
        self._paint_time(painter, area, model.stamp(capture))
        painter.restore()

    @staticmethod
    def _paint_time(painter: QPainter, area: QRectF, text: str) -> None:
        font = QFont()
        font.setFamilies(tokens.MONO)
        font.setPixelSize(12)
        width = QFontMetrics(font).horizontalAdvance(text) + 16
        box = QRectF(area.left() + 8, area.bottom() - 31, width, 24)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(current().badge))
        painter.drawRoundedRect(box, 5, 5)
        painter.setFont(font)
        painter.setPen(QColor(current().on_badge))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)


class Gallery(QListView):
    seek_requested = Signal(int)
    include_requested = Signal(str, bool)

    def __init__(self, thumbnail_path: Callable[[Capture], str]) -> None:
        super().__init__()
        QPixmapCache.setCacheLimit(CACHE_KB)
        self.captures = CaptureModel(thumbnail_path)
        self.setModel(self.captures)
        self.setItemDelegate(CaptureDelegate(self))
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setMovement(QListView.Movement.Static)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setUniformItemSizes(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName("Capturas")
        self.setAccessibleDescription("Entrar salta a ese momento. Espacio incluye o excluye.")
        self.captures.modelReset.connect(self._arrange)

    def _arrange(self) -> None:
        """Seis columnas en la ventana de referencia; menos si no caben."""
        width = self.width() - 14  # deja sitio a la barra de desplazamiento
        columns = 6 if width >= 1000 else 4 if width >= 640 else 3
        cell = max(120, width // columns)
        height = round((cell - 2 * RING) / RATIO) + 2 * RING
        self.setGridSize(QSize(cell, height))
        self.setIconSize(QSize(cell, height))
        rows = max(1, -(-self.captures.rowCount() // columns))
        # Hasta dos filas; el asomo de la tercera muestra que hay más.
        self.setFixedHeight(round(height * (rows if rows <= 2 else 2.3)) + 2)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self._arrange()

    def show_current(self, capture_id: str | None) -> None:
        index = self.captures.set_current(capture_id)
        if index.isValid():
            self.scrollTo(index)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        index = self.indexAt(event.position().toPoint())
        capture = index.data(CAPTURE)
        if event.button() != Qt.MouseButton.LeftButton or not isinstance(capture, Capture):
            super().mouseReleaseEvent(event)
            return
        box = CaptureDelegate.check_box(self.visualRect(index)).adjusted(-7, -7, 7, 7)
        if box.contains(event.position()):
            self.include_requested.emit(capture.id, not capture.included)
        else:
            self.seek_requested.emit(capture.time_ms)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        capture = self.currentIndex().data(CAPTURE)
        if isinstance(capture, Capture):
            if event.key() == Qt.Key.Key_Space:
                self.include_requested.emit(capture.id, not capture.included)
                return
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.seek_requested.emit(capture.time_ms)
                return
        super().keyPressEvent(event)
