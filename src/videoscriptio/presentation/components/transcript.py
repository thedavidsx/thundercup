"""Lista de segmentos: salta al tocar, resalta el vigente y permite corregir."""

from __future__ import annotations

from PySide6.QtCore import (
    QAbstractItemModel,
    QAbstractListModel,
    QEvent,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QRect,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QPainter,
    QPen,
    QResizeEvent,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QListView,
    QPlainTextEdit,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from videoscriptio.domain.segments import Segment
from videoscriptio.domain.timeline import format_clock
from videoscriptio.presentation.themes import tokens
from videoscriptio.presentation.themes.active import current

Index = QModelIndex | QPersistentModelIndex
SEGMENT = Qt.ItemDataRole.UserRole


class SegmentModel(QAbstractListModel):
    edited = Signal(str, str)

    def __init__(self) -> None:
        super().__init__()
        self._segments: tuple[Segment, ...] = ()
        self._rows: dict[str, int] = {}
        self.active: str | None = None
        self.editable = False
        self.long_times = False

    def show(self, segments: tuple[Segment, ...]) -> None:
        if [s.id for s in segments] == [s.id for s in self._segments]:
            # Solo cambió un texto: no se pierde la posición de la lista.
            self._segments = segments
            if segments:
                self.dataChanged.emit(self.index(0), self.index(len(segments) - 1))
            return
        self.beginResetModel()
        self._segments = segments
        self._rows = {segment.id: row for row, segment in enumerate(segments)}
        self.endResetModel()

    def set_active(self, segment_id: str | None) -> None:
        previous, self.active = self.active, segment_id
        for identifier in (previous, segment_id):
            if identifier in self._rows:
                index = self.index(self._rows[identifier])
                self.dataChanged.emit(index, index, [SEGMENT])

    def index_of(self, segment_id: str | None) -> QModelIndex:
        row = self._rows.get(segment_id or "", -1)
        return self.index(row) if row >= 0 else QModelIndex()

    def rowCount(self, parent: Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._segments)

    def data(self, index: Index, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if not index.isValid():
            return None
        segment = self._segments[index.row()]
        if role == SEGMENT:
            return segment
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            return segment.text
        if role == Qt.ItemDataRole.AccessibleTextRole:
            return f"{self.stamp(segment)}. {segment.text}"
        if role == Qt.ItemDataRole.ToolTipRole and segment.edited_text is not None:
            return f"Reconocido: {segment.original_text}"
        return None

    def stamp(self, segment: Segment) -> str:
        return format_clock(segment.start_ms, long=self.long_times)

    def setData(self, index: Index, value: object, role: int = Qt.ItemDataRole.EditRole) -> bool:
        self.edited.emit(self._segments[index.row()].id, str(value))
        return True

    def flags(self, index: Index) -> Qt.ItemFlag:
        flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        return flags | Qt.ItemFlag.ItemIsEditable if self.editable else flags


class SegmentDelegate(QStyledItemDelegate):
    MARGIN_X, MARGIN_Y = 15, 14

    def _fonts(self, option: QStyleOptionViewItem) -> tuple[QFont, QFont]:
        text = QFont(option.font)
        text.setPixelSize(tokens.BODY_PX)
        stamp = QFont()
        stamp.setFamilies(tokens.MONO)
        stamp.setPixelSize(tokens.META_PX)
        stamp.setBold(True)
        return text, stamp

    def _text_left(self, model: QAbstractItemModel) -> int:
        return self.MARGIN_X + (88 if getattr(model, "long_times", False) else 67)

    def _text_rect(self, option: QStyleOptionViewItem, index: Index) -> QRect:
        rect: QRect = option.rect
        return rect.adjusted(
            self._text_left(index.model()), self.MARGIN_Y, -self.MARGIN_X, -self.MARGIN_Y
        )

    def sizeHint(self, option: QStyleOptionViewItem, index: Index) -> QSize:
        view: QWidget = option.widget
        width = view.viewport().width() if isinstance(view, QListView) else 400
        available = width - self._text_left(index.model()) - self.MARGIN_X
        metrics = QFontMetrics(self._fonts(option)[0])
        bounds = metrics.boundingRect(
            QRect(0, 0, max(80, available), 100_000),
            Qt.TextFlag.TextWordWrap.value,
            index.data() or " ",
        )
        return QSize(width, bounds.height() + 2 * self.MARGIN_Y)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: Index) -> None:
        model, segment = index.model(), index.data(SEGMENT)
        if not isinstance(segment, Segment) or not isinstance(model, SegmentModel):
            return
        rect: QRect = option.rect
        state: QStyle.StateFlag = option.state
        text_font, stamp_font = self._fonts(option)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        theme = current()
        if segment.id == model.active:
            painter.setBrush(QColor(theme.action))
            painter.drawRoundedRect(rect, 9, 9)
            painter.setBrush(QColor(theme.selection))
            painter.drawRoundedRect(rect.adjusted(3, 0, 0, 0), 8, 8)
        elif state & QStyle.StateFlag.State_MouseOver:
            painter.setBrush(QColor(theme.hover))
            painter.drawRoundedRect(rect, 9, 9)
        if state & QStyle.StateFlag.State_HasFocus:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(theme.focus), 2))
            painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 8, 8)
        painter.setFont(stamp_font)
        painter.setPen(QColor(theme.action))
        top = rect.adjusted(self.MARGIN_X, self.MARGIN_Y + 2, 0, 0)
        painter.drawText(top, Qt.AlignmentFlag.AlignTop, model.stamp(segment))
        painter.setFont(text_font)
        painter.setPen(QColor(theme.text))
        painter.drawText(
            self._text_rect(option, index), Qt.TextFlag.TextWordWrap.value, segment.text
        )
        painter.restore()

    def createEditor(self, parent: QWidget, option: QStyleOptionViewItem, index: Index) -> QWidget:
        editor = QPlainTextEdit(parent)
        editor.setTabChangesFocus(True)
        editor.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        editor.setAccessibleName("Corregir texto")
        editor.setAccessibleDescription("Entrar guarda. Escape descarta el cambio.")
        return editor

    def setEditorData(self, editor: QWidget, index: Index) -> None:
        if isinstance(editor, QPlainTextEdit):
            editor.setPlainText(index.data(Qt.ItemDataRole.EditRole))
            editor.selectAll()

    def setModelData(self, editor: QWidget, model: QAbstractItemModel, index: Index) -> None:
        if isinstance(editor, QPlainTextEdit):
            model.setData(index, editor.toPlainText())

    def updateEditorGeometry(
        self, editor: QWidget, option: QStyleOptionViewItem, index: Index
    ) -> None:
        editor.setGeometry(self._text_rect(option, index).adjusted(-10, -10, 6, 10))

    def eventFilter(self, editor: QObject, event: QEvent) -> bool:
        if isinstance(event, QKeyEvent) and event.type() == QEvent.Type.KeyPress:
            enter = event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            if enter and isinstance(editor, QWidget):
                self.commitData.emit(editor)
                self.closeEditor.emit(editor)
                return True
        return super().eventFilter(editor, event)


class TranscriptList(QListView):
    seek_requested = Signal(int)
    scrolled_by_user = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.segments = SegmentModel()
        self.setModel(self.segments)
        self.setItemDelegate(SegmentDelegate(self))
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMouseTracking(True)
        self.setAccessibleName("Transcripción")
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.clicked.connect(self._activate)
        self.verticalScrollBar().sliderMoved.connect(lambda _v: self.scrolled_by_user.emit())

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.scheduleDelayedItemsLayout()  # el alto de cada fila depende del ancho

    def finish_editing(self) -> None:
        """Guarda lo que se esté corrigiendo y cierra el editor."""
        editor = self.viewport().findChild(QPlainTextEdit)
        if self.editing and isinstance(editor, QPlainTextEdit):
            self.commitData(editor)
            self.closeEditor(editor, QStyledItemDelegate.EndEditHint.NoHint)

    @property
    def editing(self) -> bool:
        return self.state() == QAbstractItemView.State.EditingState

    def set_editable(self, editable: bool) -> None:
        self.segments.editable = editable

    def show_active(self) -> None:
        index = self.segments.index_of(self.segments.active)
        if index.isValid():
            self.scrollTo(index, QAbstractItemView.ScrollHint.EnsureVisible)

    def _activate(self, index: QModelIndex) -> None:
        segment = index.data(SEGMENT)
        if self.segments.editable:
            self.edit(index)
        elif isinstance(segment, Segment):
            self.seek_requested.emit(segment.start_ms)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._activate(self.currentIndex())
        elif event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Left, Qt.Key.Key_Right):
            event.ignore()  # los atiende la página
        else:
            self.scrolled_by_user.emit()
            super().keyPressEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        self.scrolled_by_user.emit()
        super().wheelEvent(event)
