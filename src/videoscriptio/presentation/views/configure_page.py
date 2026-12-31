from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from videoscriptio.domain.options import INTERVAL_CHOICES_S, MAX_INTERVAL_MS, CaptureMethod
from videoscriptio.domain.voice_prompt import MAX_NAMES_CHARS, clean_names
from videoscriptio.presentation.components.form import CheckBox, ComboBox, OptionRow
from videoscriptio.presentation.components.player import VideoPlayer, VideoSurface
from videoscriptio.presentation.components.responsive import ResponsiveRow
from videoscriptio.presentation.components.widgets import Card, Page, button, elide, label, line
from videoscriptio.presentation.themes import tokens
from videoscriptio.presentation.viewmodels.configure import (
    LANGUAGES,
    METHOD_HELP,
    METHODS,
    ConfigureViewModel,
)
from videoscriptio.presentation.viewmodels.session import SessionViewModel
from videoscriptio.presentation.viewmodels.speech_model import ModelRow

CUSTOM = "custom"


class ConfigurePage(Page):
    change_video_requested = Signal()
    start_requested = Signal()

    def __init__(
        self, session: SessionViewModel, configure: ConfigureViewModel, player: VideoPlayer
    ) -> None:
        super().__init__(tokens.CONTENT_WIDTH, 26)
        self._session = session
        self._configure = configure
        self.column.addLayout(self._heading())
        self.column.addWidget(ResponsiveRow(self._left(player), self._right(), (1, 1)))
        self.column.addStretch(1)
        player.failed.connect(self.playback_error.show)
        session.replaced.connect(self.playback_error.hide)
        session.changed.connect(self.refresh)
        configure.changed.connect(self.refresh)
        self.refresh()

    def _heading(self) -> QHBoxLayout:
        self.title = label("", "title")
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.summary = label("", "muted")
        text = QVBoxLayout()
        text.setSpacing(6)
        text.addWidget(self.title)
        text.addWidget(self.summary)
        self.change_video = button("Cambiar video")
        self.change_video.clicked.connect(self.change_video_requested)
        row = QHBoxLayout()
        row.addLayout(text, 1)
        row.addWidget(self.change_video, alignment=Qt.AlignmentFlag.AlignVCenter)
        return row

    def _left(self, player: VideoPlayer) -> QWidget:
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(tokens.GAP)
        self.surface = VideoSurface(player, ratio=2.25, badge=True)
        self.playback_error = label(
            "El archivo es válido, pero este equipo no puede reproducirlo. "
            "Igual puedes extraer texto e imágenes.",
            "note",
            wrap=True,
        )
        self.playback_error.hide()
        card = Card(spacing=6)
        self.output = label("", "muted")
        self.output.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.output.setWordWrap(True)
        self.choose_output = button("Elegir carpeta")
        self.choose_output.clicked.connect(self._choose_output)
        self.output_warning = label("", "note", wrap=True)
        card.body.addWidget(label("Destino", "section"))
        card.body.addWidget(self.output)
        card.body.addWidget(self.output_warning)
        card.body.addSpacing(10)
        card.body.addWidget(line())
        card.body.addSpacing(10)
        card.body.addWidget(self.choose_output, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.surface)
        layout.addWidget(self.playback_error)
        layout.addWidget(card)
        layout.addStretch(1)
        return host

    def _right(self) -> QWidget:
        update = self._configure.update
        self.transcribe = CheckBox("Transcripción de audio", strong=True)
        self.transcribe.clicked.connect(lambda on: update(transcribe=on))
        self.transcription_reason = label("", "muted", wrap=True)
        self.language = ComboBox("Idioma", LANGUAGES)
        self.language.activated.connect(lambda _i: update(language=self.language.currentData()))
        self.model_row = self._model_row()
        self.captures = CheckBox("Capturas de pantalla", strong=True)
        self.captures.clicked.connect(lambda on: update(captures=on))
        self.method = ComboBox("Método", METHODS)
        for index, (_, method) in enumerate(METHODS):
            self.method.setItemData(index, METHOD_HELP[method], Qt.ItemDataRole.ToolTipRole)
        # Qt devuelve el valor de un StrEnum como `str`: se convierte al salir de la lista.
        self.method.activated.connect(
            lambda _i: update(method=CaptureMethod(self.method.currentData()))
        )
        choices = [(str(s), s * 1000) for s in INTERVAL_CHOICES_S]
        self.interval = ComboBox("Intervalo en segundos", [*choices, ("Personalizado", CUSTOM)])
        self.interval.activated.connect(self._interval_chosen)
        self.custom_interval = QSpinBox()
        self.custom_interval.setRange(1, MAX_INTERVAL_MS // 1000)
        self.custom_interval.setAccessibleName("Intervalo personalizado en segundos")
        self.custom_interval.setFixedWidth(96)
        self.custom_interval.valueChanged.connect(lambda s: update(interval_ms=s * 1000))
        self.skip_similar = CheckBox("Evitar imágenes repetidas")
        self.skip_similar.clicked.connect(lambda on: update(skip_similar=on))
        self.language_row = OptionRow("Idioma", self.language)
        self.names = QLineEdit()
        self.names.setMaxLength(MAX_NAMES_CHARS)
        self.names.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.names.setPlaceholderText("Ej.: Marcela Soto, ACME")
        self.names.setAccessibleName("Nombres y palabras del video")
        self.names.setAccessibleDescription(
            "Opcional. Nombres de personas, empresas o siglas que aparecen en el video"
        )
        self.names.textEdited.connect(lambda text: update(hotwords=clean_names(text)))
        self.names_row = self._names_row()
        self.method_row = OptionRow("Método", self.method)
        self.interval_row = OptionRow("Intervalo (segundos)", self.custom_interval, self.interval)
        self.similar_row = OptionRow(self.skip_similar)
        self.note = label("", "note", wrap=True)
        self.start = button("Procesar video  ", "primary", "next", icon_after=True)
        self.start.clicked.connect(self.start_requested)
        card = Card()
        body = card.body
        body.addWidget(label("¿Qué quieres extraer?", "section"))
        for widget in (
            OptionRow(self.transcribe),
            self.transcription_reason,
            self.language_row,
            self.names_row,
            self.model_row,
            OptionRow(self.captures),
            self.method_row,
            self.interval_row,
            self.similar_row,
        ):
            body.addWidget(widget)
        body.addSpacing(18)
        body.addWidget(self.note)
        body.addSpacing(18)
        body.addWidget(
            self.start, alignment=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignAbsolute
        )
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(card)
        layout.addStretch(1)
        return host

    def _names_row(self) -> QWidget:
        """Etiqueta arriba y el campo debajo, a todo el ancho: un nombre largo se ve completo."""
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 14, 0, 14)
        layout.setSpacing(2)
        text = label("Nombres y palabras del video")
        text.setBuddy(self.names)
        layout.addWidget(text)
        layout.addWidget(label("Opcional. Personas, empresas o siglas.", "meta"))
        layout.addSpacing(6)
        layout.addWidget(self.names)
        outer = QVBoxLayout()
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        row = QWidget()
        outer.addWidget(host)
        outer.addWidget(line())
        row.setLayout(outer)
        return row

    def _model_row(self) -> QWidget:
        model = self._configure.model
        self.model_text = label("", "strong", wrap=True)
        self.model_notice = label("", "muted", wrap=True)
        self.model_error = label("", "error", wrap=True)
        self.model_bar = QProgressBar()
        self.model_bar.setTextVisible(False)
        self.model_bar.setFixedHeight(8)
        self.model_bar.setAccessibleName("Avance de la descarga")
        self.model_cancel = button("Cancelar descarga")
        self.model_cancel.clicked.connect(model.cancel)
        self.model_retry = button("Reintentar")
        self.model_retry.setAccessibleName("Reintentar la descarga")
        self.model_retry.clicked.connect(model.retry)
        self.model_folder = button("Usar uno de mi equipo", "flat")
        self.model_folder.clicked.connect(self._choose_model)
        self.model_folder_hint = label(model.folder_hint, "meta", wrap=True)
        self.model_cards = QVBoxLayout()
        self.model_cards.setSpacing(10)
        self._cards: list[tuple[ModelRow, QPushButton | None]] = []
        actions = QHBoxLayout()
        actions.addWidget(self.model_cancel)
        actions.addWidget(self.model_retry)
        actions.addWidget(self.model_folder)
        actions.addStretch(1)
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 14, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(self.model_text)
        layout.addLayout(self.model_cards)
        layout.addWidget(self.model_bar)
        layout.addWidget(self.model_notice)
        layout.addWidget(self.model_error)
        layout.addLayout(actions)
        layout.addWidget(self.model_folder_hint)
        layout.addWidget(line())
        return host

    def _card(self, row: ModelRow) -> tuple[QWidget, QPushButton | None]:
        """Un modelo: qué es, en qué se diferencia, y la acción que corresponde."""
        card = QWidget()
        card.setObjectName(f"model-{row.key}")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        head = QHBoxLayout()
        head.addWidget(label(row.title, "strong"))
        head.addStretch(1)
        head.addWidget(label(row.status, "meta"))
        layout.addLayout(head)
        layout.addWidget(label(row.detail, "muted", wrap=True))
        action: QPushButton | None = None
        if row.action:
            action = button(row.action_text)
            action.setAccessibleName(f"{row.action_text}: modelo {row.title}")
            action.clicked.connect(lambda: self._model_action(row))
            layout.addWidget(action, alignment=Qt.AlignmentFlag.AlignLeft)
        return card, action

    def _model_action(self, row: ModelRow) -> None:
        if row.action == "download":
            self._ask_consent(row.key)
        else:
            self._configure.model.choose(row.key)

    def _ask_consent(self, key: str) -> None:
        box = QMessageBox(
            QMessageBox.Icon.Question, "VideoScriptio", "¿Descargar el modelo de voz?", parent=self
        )
        box.setInformativeText(self._configure.model.consent_detail(key))
        accept = box.addButton("Descargar", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(box.addButton("Ahora no", QMessageBox.ButtonRole.RejectRole))
        box.exec()
        if box.clickedButton() is accept:
            self._configure.model.install(key)

    def _choose_model(self) -> None:
        # Se elige el archivo, no la carpeta: el selector de carpetas de Windows no muestra
        # archivos y una carpeta correcta se ve vacía.
        path, _filter = QFileDialog.getOpenFileName(
            self, "Elegir el archivo model.bin del modelo de voz", "", "Modelo de voz (model.bin)"
        )
        self._configure.model.use_file(path)

    def _refresh_model(self) -> None:
        model = self._configure.model
        self.model_row.setVisible(self._configure.options.transcribe)
        self.model_text.setText(model.text)
        self.model_notice.setText(model.notice)
        self.model_notice.setVisible(bool(model.notice) and not model.downloading)
        self.model_error.setText(model.error)
        self.model_error.setVisible(bool(model.error))
        self.model_bar.setVisible(bool(model.downloading))
        self.model_bar.setValue(model.percent)
        self.model_cancel.setVisible(bool(model.downloading))
        self.model_retry.setVisible(bool(model.retry_key))
        self.model_folder.setVisible(not model.downloading)
        self.model_folder_hint.setVisible(not model.downloading)
        rows = model.rows
        if rows != tuple(row for row, _ in self._cards):
            while self.model_cards.count():
                item = self.model_cards.takeAt(0)
                widget = item.widget() if item is not None else None
                if widget is not None:
                    widget.deleteLater()
            self._cards = []
            for row in rows:
                card, action = self._card(row)
                self.model_cards.addWidget(card)
                self._cards.append((row, action))
        for _row, action in self._cards:
            if action is not None:
                action.setEnabled(not model.downloading)

    def _interval_chosen(self, _index: int) -> None:
        data = self.interval.currentData()
        if data == CUSTOM:
            self.custom_interval.show()
            self.custom_interval.setFocus()
        else:
            self.custom_interval.hide()
            self._configure.update(interval_ms=data)

    def _choose_output(self) -> None:
        current = self._configure.output_dir
        start = current if current.is_dir() else current.parent
        self._configure.choose_output(
            QFileDialog.getExistingDirectory(self, "Elegir carpeta de destino", str(start))
        )

    def refresh(self) -> None:
        options, media = self._configure.options, self._session.media
        self.title.setText(elide(self.title, media.name) if media else "")
        self.title.setToolTip(media.name if media else "")
        self.summary.setText(self._session.summary)
        self.output.setText(str(self._configure.output_dir))
        self.output_warning.setText(self._configure.output_warning)
        self.output_warning.setVisible(bool(self._configure.output_warning))
        self.transcribe.setChecked(options.transcribe)
        self.transcribe.setEnabled(self._configure.can_transcribe)
        self.transcription_reason.setText(self._configure.transcription_reason)
        self.transcription_reason.setVisible(bool(self._configure.transcription_reason))
        self.language_row.setVisible(options.transcribe)
        self.language.select(options.language)
        self.names_row.setVisible(options.transcribe)
        if clean_names(self.names.text()) != options.hotwords:
            self.names.setText(options.hotwords)
        self._refresh_model()
        self.captures.setChecked(options.captures)
        self.method_row.setVisible(options.captures)
        self.method.select(options.method)
        self.method.setToolTip(METHOD_HELP[options.method])
        self.interval_row.setVisible(options.captures and options.method.uses_interval)
        self.custom_interval.setValue(options.interval_ms // 1000)
        custom = options.interval_ms // 1000 not in INTERVAL_CHOICES_S
        if custom or not self.custom_interval.hasFocus():
            self.custom_interval.setVisible(custom)
            self.interval.select(CUSTOM if custom else options.interval_ms)
        self.similar_row.setVisible(options.captures and options.method != "manual")
        self.skip_similar.setChecked(options.skip_similar)
        self.note.setText(self._configure.note)
        self.start.setEnabled(self._configure.can_start)
