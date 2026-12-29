import sys

import pytest
from PySide6.QtCore import QObject, Signal

from videoscriptio.bootstrap.settings import synced_folders
from videoscriptio.domain.media import Media
from videoscriptio.domain.options import CaptureMethod, ExtractionOptions
from videoscriptio.presentation.viewmodels.configure import ConfigureViewModel
from videoscriptio.presentation.viewmodels.session import SessionViewModel


class FakeModel(QObject):
    changed = Signal()
    available = True


def media(audio=True):
    return Media("a", "v.mp4", "/x/v.mp4", 30_000, 320, 240, 0, audio)


class Memory:
    def __init__(self, folder=""):
        self.folder = folder

    def recall(self):
        return self.folder

    def remember(self, folder):
        self.folder = folder


@pytest.fixture
def make(qapp, tmp_path):
    def build(audio=True, memory=None):
        session = SessionViewModel(None, None)
        configure = ConfigureViewModel(session, FakeModel(), tmp_path, memory or Memory())
        session._opened(media(audio))
        return session, configure

    return build


def test_the_chosen_folder_is_remembered_and_used_next_time(make, tmp_path):
    memory = Memory()
    _, configure = make(memory=memory)
    assert configure.output_dir == tmp_path
    chosen = tmp_path / "mis capturas"
    configure.choose_output(str(chosen))
    assert configure.output_dir == chosen
    assert memory.folder == str(chosen)
    _, next_session = make(memory=memory)
    assert next_session.output_dir == chosen


def test_cancelling_the_folder_dialog_changes_and_remembers_nothing(make, tmp_path):
    memory = Memory()
    _, configure = make(memory=memory)
    configure.choose_output("")
    assert configure.output_dir == tmp_path
    assert memory.folder == ""


@pytest.mark.parametrize(
    ("folder", "warned"),
    [
        ("OneDrive", True),
        ("OneDrive/Documentos/VideoScriptio", True),
        ("Documentos/VideoScriptio", False),
        ("OneDrive - copia/VideoScriptio", False),  # empieza igual, pero es otra carpeta
    ],
)
def test_only_a_destination_inside_onedrive_is_warned(qapp, tmp_path, folder, warned):
    session = SessionViewModel(None, None)
    configure = ConfigureViewModel(
        session, FakeModel(), tmp_path, Memory(), synced_folders=(tmp_path / "OneDrive",)
    )
    session._opened(media())
    configure.choose_output(str(tmp_path / folder))
    assert bool(configure.output_warning) is warned
    assert configure.can_start  # avisa, no impide
    if warned:
        assert "OneDrive" in configure.output_warning


@pytest.mark.skipif(sys.platform != "win32", reason="en Windows la ruta no distingue mayúsculas")
def test_the_onedrive_warning_ignores_letter_case(qapp, tmp_path):
    configure = ConfigureViewModel(
        SessionViewModel(None, None),
        FakeModel(),
        tmp_path / "onedrive" / "videos",
        Memory(),
        synced_folders=(tmp_path / "OneDrive",),
    )
    assert configure.output_warning


def test_without_onedrive_nothing_is_warned(make):
    _, configure = make()
    assert configure.output_warning == ""


def test_the_onedrive_folders_come_from_what_windows_declares(tmp_path):
    personal, work = tmp_path / "OneDrive", tmp_path / "OneDrive - ACME"
    environment = {
        "OneDrive": str(work),
        "OneDriveCommercial": str(work),  # la misma cuenta, anunciada dos veces
        "OneDriveConsumer": str(personal),
        "OTRA": str(tmp_path),
    }
    assert set(synced_folders(environment)) == {personal, work}


def test_an_empty_or_relative_onedrive_variable_is_ignored():
    # «.» contendría cualquier ruta relativa y «» es la carpeta actual.
    assert synced_folders({"OneDrive": "", "OneDriveConsumer": "relativa"}) == ()
    assert synced_folders({}) == ()


def test_options_reject_impossible_intervals():
    for interval in (0, -1, 3_600_001):
        with pytest.raises(ValueError, match="rango"):
            ExtractionOptions(interval_ms=interval)


def test_without_audio_only_images_are_offered(make):
    _, configure = make(audio=False)
    assert not configure.options.transcribe
    assert not configure.can_transcribe
    assert "no tiene audio" in configure.transcription_reason
    assert configure.can_start


def test_without_a_model_only_images_can_start(make):
    _, configure = make()
    configure.model.available = False
    assert not configure.can_start
    assert "modelo" in configure.note
    configure.update(transcribe=False)
    assert configure.can_start


def test_nothing_selected_cannot_start(make):
    _, configure = make()
    configure.update(transcribe=False, captures=False)
    assert not configure.can_start
    assert "al menos una" in configure.note


def test_pure_interval_keeps_the_cadence_unless_asked(make):
    _, configure = make()
    assert configure.options.skip_similar
    configure.update(method=CaptureMethod.INTERVAL)
    assert not configure.options.skip_similar
    configure.update(skip_similar=True)
    configure.update(interval_ms=5000)
    assert configure.options.skip_similar


def test_a_new_video_clears_the_previous_choices(make):
    session, configure = make()
    configure.update(method=CaptureMethod.MANUAL, language="es")
    session._opened(media())
    assert configure.options == ExtractionOptions()


def test_replacing_asks_only_when_there_are_changes(make, qtbot):
    session, _ = make()
    session.mark_changed()
    with qtbot.waitSignal(session.replace_confirmation_needed) as asked:
        session.open("/otro.mp4")
    assert asked.args == ["/otro.mp4"]
    assert session.has_unsaved_changes
    session._opened(media())
    assert not session.has_unsaved_changes
