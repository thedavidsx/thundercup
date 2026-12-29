from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QKeyEvent, QKeySequence, QResizeEvent, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from videoscriptio.presentation.components.copy_for_ai import CopyForAi
from videoscriptio.presentation.components.gallery import Gallery
from videoscriptio.presentation.components.icons import icon
from videoscriptio.presentation.components.player import STEP_MS, VideoPlayer, VideoSurface
from videoscriptio.presentation.components.timeline import Timeline
from videoscriptio.presentation.components.transcript import TranscriptList
from videoscriptio.presentation.components.widgets import Card, Page, button, elide, label
from videoscriptio.presentation.themes import tokens
from videoscriptio.presentation.themes.active import current, follow_theme
from videoscriptio.presentation.themes.theme import Theme
from videoscriptio.presentation.viewmodels.review import ReviewViewModel
from videoscriptio.presentation.viewmodels.session import SessionViewModel

STACK_BELOW = 1000


class ReviewPage(Page):
    configure_requested = Signal()
    export_requested = Signal()

    def __init__(
        self, session: SessionViewModel, review: ReviewViewModel, player: VideoPlayer
    ) -> None:
        super().__init__(tokens.CONTENT_WIDTH, 26)
        self._session = session
        self._review = review
        self._player = player
        self._following = True
        self.panels = QSplitter(Qt.Orientation.Horizontal)
        self.panels.setHandleWidth(tokens.GAP)
        self.panels.setChildrenCollapsible(False)
        self.player_panel = self._player_panel()
        self.text_panel = self._text_panel()
        self.panels.addWidget(self.player_panel)
        self.panels.addWidget(self.text_panel)
        self.panels.setStretchFactor(0, 56)
        self.panels.setStretchFactor(1, 44)
        self.panels.setSizes([737, 579])
        self.gallery_panel = self._gallery_panel()
        self.error = label("", "error", wrap=True)
        self.column.addLayout(self._heading())
        self.column.addWidget(self.error)
        self.column.addWidget(self.panels, 1)
        self.column.addWidget(self.gallery_panel)
        self._connect()
        self.refresh()
        # Los iconos de reproducir y corregir dependen del estado y del tema.
        follow_theme(self, self._restyle)

    # --- construcción

    def _heading(self) -> QHBoxLayout:
        self.title = label("", "title")
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.summary = label("", "muted")
        text = QVBoxLayout()
        text.setSpacing(6)
        text.addWidget(self.title)
        text.addWidget(self.summary)
        self.configure = button("Configurar")
        self.configure.clicked.connect(self.configure_requested)
        self.export = button("  Exportar", "primary", "export")
        self.export.setToolTip("Exportar (Ctrl+E)")
        self.export.clicked.connect(self.export_requested)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addLayout(text, 1)
        row.addWidget(self.configure, alignment=Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.export, alignment=Qt.AlignmentFlag.AlignVCenter)
        return row

    def _player_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("player")
        panel.setMinimumWidth(380)
        self.surface = VideoSurface(self._player, ratio=16 / 9)
        self.surface.round_bottom = False
        self.surface.max_height = 460
        self.timeline = Timeline()
        self.back = button("−5 s", "flat")
        self.back.setAccessibleName("Retroceder cinco segundos")
        self.forward = button("+5 s", "flat")
        self.forward.setAccessibleName("Avanzar cinco segundos")
        self.play = QPushButton()
        self.play.setObjectName("play")
        self.play.setFixedSize(42, 42)
        self.play.setIconSize(QSize(18, 18))
        self.play.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clock = label("")
        self.clock.setObjectName("clock")
        self.capture = button("  Capturar")
        self.capture.setObjectName("capture")
        follow_theme(self.capture, lambda c: self.capture.setIcon(icon("camera", c.on_player)))
        self.capture.setAccessibleDescription("Agrega la imagen del instante actual")
        row = QHBoxLayout()
        row.setSpacing(12)
        for widget in (self.back, self.play, self.forward, self.clock):
            row.addWidget(widget)
        row.addStretch(1)
        row.addWidget(self.capture)
        controls = QVBoxLayout()
        controls.setContentsMargins(20, 14, 20, 16)
        controls.setSpacing(12)
        controls.addStretch(1)
        controls.addWidget(self.timeline)
        controls.addLayout(row)
        controls.addStretch(1)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.surface)
        layout.addLayout(controls, 1)
        return panel

    def _text_panel(self) -> QWidget:
        card = Card(padding=0)
        card.setMinimumWidth(320)
        card.setMinimumHeight(380)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar texto…")
        self.search.setAccessibleName("Buscar en la transcripción")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(90)
        self.search.setMaximumWidth(170)
        self.search.setObjectName("search")
        self.edit = button("", "flat", "edit")
        self.edit.setCheckable(True)
        top = QHBoxLayout()
        top.setContentsMargins(24, 24, 24, 12)
        top.addWidget(label("Transcripción", "section"))
        top.addStretch(1)
        top.addWidget(self.search)
        top.addWidget(self.edit)
        self.transcript = TranscriptList()
        self.empty = label("", "muted", wrap=True)
        self.empty.setContentsMargins(24, 12, 24, 24)
        self.follow = button("Volver al instante actual", "flat")
        self.copy_ai = CopyForAi(lambda: self._review.text_for_ai)
        card.body.addLayout(top)
        listing = QVBoxLayout()
        listing.setContentsMargins(12, 0, 6, 10)
        listing.addWidget(self.transcript, 1)
        listing.addWidget(self.empty)
        listing.addWidget(self.follow, alignment=Qt.AlignmentFlag.AlignHCenter)
        card.body.addLayout(listing, 1)
        footer = QVBoxLayout()
        footer.setContentsMargins(24, 0, 24, 18)
        footer.addWidget(self.copy_ai)
        card.body.addLayout(footer)
        return card

    def _gallery_panel(self) -> QWidget:
        card = Card(padding=0)
        card.body.setContentsMargins(16, 16, 10, 14)
        card.body.setSpacing(8)
        self.counter = label("", "meta")
        self.select_all = button("", "flat")
        self.gallery = Gallery(self._review.thumbnail_path)
        self.no_captures = label("Usa Capturar para agregar la imagen del momento actual.", "muted")
        row = QHBoxLayout()
        row.setContentsMargins(6, 0, 12, 0)
        row.setSpacing(12)
        row.addWidget(label("Capturas", "section"))
        row.addWidget(self.counter)
        row.addStretch(1)
        row.addWidget(self.select_all)
        card.body.addLayout(row)
        card.body.addWidget(self.gallery)
        card.body.addWidget(self.no_captures)
        return card

    def _connect(self) -> None:
        review, player = self._review, self._player
        self.back.clicked.connect(lambda: player.step(-STEP_MS))
        self.forward.clicked.connect(lambda: player.step(STEP_MS))
        self.play.clicked.connect(player.toggle)
        self.capture.clicked.connect(review.capture_now)
        self.timeline.valueChanged.connect(player.seek)
        self.search.textChanged.connect(self._search)
        self.edit.toggled.connect(self._toggle_edit)
        self.follow.clicked.connect(lambda: self._set_following(True))
        self.select_all.clicked.connect(review.toggle_all)
        self.transcript.seek_requested.connect(self._jump)
        self.transcript.scrolled_by_user.connect(lambda: self._set_following(False))
        self.transcript.segments.edited.connect(review.edit)
        self.gallery.seek_requested.connect(self._jump)
        self.gallery.include_requested.connect(review.include)
        player.position_changed.connect(self._moved)
        player.playing_changed.connect(lambda _on: self._show_play())
        review.segments_changed.connect(self._show_segments)
        review.captures_changed.connect(self._show_captures)
        review.active_changed.connect(self._show_active)
        review.waveform_changed.connect(lambda: self.timeline.set_peaks(review.waveform))
        review.status_changed.connect(self.refresh)
        self._session.replaced.connect(self._new_video)
        within = Qt.ShortcutContext.WidgetWithChildrenShortcut
        QShortcut(QKeySequence("Ctrl+F"), self, self._focus_search, context=within)
        QShortcut(QKeySequence("Ctrl+E"), self, self.export_requested.emit, context=within)

    # --- reacciones

    def refresh(self) -> None:
        media, review = self._session.media, self._review
        self.title.setText(elide(self.title, media.name) if media else "")
        self.title.setToolTip(media.name if media else "")
        self.summary.setText(self._session.summary)
        self.text_panel.setVisible(review.shows_text)
        self.gallery_panel.setVisible(review.shows_captures)
        self.capture.setVisible(review.shows_captures)
        self.capture.setEnabled(not review.capturing)
        self.error.setText(review.error)
        self.error.setVisible(bool(review.error))
        self._show_play()
        self._show_edit()

    def _new_video(self) -> None:
        media = self._session.media
        long = media is not None and media.duration_ms >= 3_600_000
        self.transcript.segments.long_times = self.gallery.captures.long_times = long
        self.timeline.setRange(0, media.duration_ms - 1 if media else 0)
        self.surface.clear()
        self.search.clear()
        self.edit.setChecked(False)
        self._set_following(True)
        self.refresh()

    def _moved(self, position_ms: int) -> None:
        self.timeline.show_position(position_ms)
        self.clock.setText(self._player.clock)
        self._review.move_to(position_ms)

    def _restyle(self, _theme: Theme) -> None:
        self._show_play()
        self._show_edit()

    def _show_play(self) -> None:
        playing = self._player.playing
        self.play.setIcon(icon("pause" if playing else "play", current().on_play))
        self.play.setAccessibleName("Pausar" if playing else "Reproducir")
        self.play.setToolTip("Pausar (Espacio)" if playing else "Reproducir (Espacio)")

    def _show_segments(self) -> None:
        segments = self._review.segments
        self.transcript.segments.show(segments)
        self.transcript.setVisible(bool(segments))
        self.empty.setText(self._review.empty_text)
        self.empty.setVisible(not segments)
        self.copy_ai.setVisible(bool(self._review.review.segments))
        self.copy_ai.refresh()
        self._show_active()

    def _show_captures(self) -> None:
        captures = self._review.review.captures
        self.gallery.captures.show(captures)
        self.gallery.setVisible(bool(captures))
        self.no_captures.setVisible(not captures)
        self.counter.setText(self._review.counter if captures else "")
        self.select_all.setVisible(bool(captures))
        self.select_all.setText(
            "Desmarcar todas" if self._review.all_included else "Seleccionar todas"
        )

    def _show_active(self) -> None:
        self.transcript.segments.set_active(self._review.active_segment)
        self.gallery.show_current(self._review.current_capture)
        if self._following and not self.transcript.editing:
            self.transcript.show_active()

    def _jump(self, position_ms: int) -> None:
        self._set_following(True)
        self._player.seek(position_ms)

    def _set_following(self, following: bool) -> None:
        self._following = following
        self.follow.setVisible(not following)
        if following:
            self.transcript.show_active()

    def _search(self, query: str) -> None:
        self._review.search(query)
        self._set_following(not query)

    def _toggle_edit(self, editing: bool) -> None:
        if not editing:
            self.transcript.finish_editing()
        self.transcript.set_editable(editing)
        if editing:
            self._player.pause()
            self._set_following(False)
        self._show_edit()

    def _show_edit(self) -> None:
        editing = self.edit.isChecked()
        self.edit.setText("Listo" if editing else "")
        c = current()
        self.edit.setIcon(icon("edit", c.action if editing else c.muted))
        self.edit.setAccessibleName("Terminar de corregir" if editing else "Corregir texto")
        self.edit.setToolTip(
            "Terminar de corregir" if editing else "Corregir texto: elige una frase y escribe"
        )

    def _focus_search(self) -> None:
        if self.text_panel.isVisible():
            self.search.setFocus()
            self.search.selectAll()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        narrow = event.size().width() < STACK_BELOW
        self.panels.setOrientation(Qt.Orientation.Vertical if narrow else Qt.Orientation.Horizontal)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        # Llega solo lo que no usó el control con foco: al escribir manda el editor.
        if event.key() == Qt.Key.Key_Space:
            self._player.toggle()
        elif event.key() == Qt.Key.Key_Left:
            self._player.step(-STEP_MS)
        elif event.key() == Qt.Key.Key_Right:
            self._player.step(STEP_MS)
        else:
            super().keyPressEvent(event)
