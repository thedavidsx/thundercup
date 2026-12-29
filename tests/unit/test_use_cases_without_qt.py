"""Prueba decisiva de T01, primera mitad: los casos de uso con dobles y sin Qt."""

from videoscriptio.application.captures.add_capture import AddCapture
from videoscriptio.application.captures.store_capture import StoreCapture
from videoscriptio.application.ports.images import ReducedImage
from videoscriptio.application.ports.media import Frame, ValidatedSource
from videoscriptio.application.video.open_video import OpenVideo
from videoscriptio.domain.captures import CaptureOrigin
from videoscriptio.domain.media import Media

MEDIA = Media("a", "v.mp4", "/x/v.mp4", 30_000, 320, 240, 0, True)


class FakeReader:
    def __init__(self):
        self.asked = []

    def read(self, media, at_ms, cancellation=None):
        self.asked.append(at_ms)
        return Frame(time_ms=at_ms - at_ms % 33, width=320, height=240, png=b"\x89PNG")


class FakeImages:
    def reduce(self, png):
        return ReducedImage(b"jpg", b"huella")


class FakeFolder:
    id = "x"

    def __init__(self):
        self.files = {}

    def write(self, name, content):
        self.files[name] = content


def test_saves_the_frame_with_its_real_time():
    folder = FakeFolder()
    capture = AddCapture(StoreCapture(FakeReader(), FakeImages())).execute(MEDIA, 1000, folder)
    assert capture.time_ms == 990
    assert capture.origin is CaptureOrigin.MANUAL
    assert folder.files == {capture.file: b"\x89PNG", capture.thumbnail: b"jpg"}


def test_never_asks_past_the_end():
    reader = FakeReader()
    AddCapture(StoreCapture(reader, FakeImages())).execute(MEDIA, 99_000, FakeFolder())
    assert reader.asked == [29_999]


def test_probe_only_sees_validated_sources():
    validated = ValidatedSource("/x/v.mp4", "v.mp4", 1, 1)

    class Validator:
        def validate(self, source):
            return validated

    class Probe:
        def probe(self, source):
            assert source is validated
            return MEDIA

    assert OpenVideo(Validator(), Probe()).execute("lo que sea") is MEDIA
