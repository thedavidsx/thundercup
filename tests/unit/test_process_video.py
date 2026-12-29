import re
from dataclasses import replace

import pytest

from videoscriptio.application.captures.extract_captures import CaptureLimits, ExtractCaptures
from videoscriptio.application.captures.store_capture import StoreCapture
from videoscriptio.application.ports.images import ReducedImage
from videoscriptio.application.ports.media import Frame
from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.application.synchronization.process_video import ProcessVideo
from videoscriptio.domain.captures import CaptureOrigin, interval_instants, merge_instants
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.job import Incident, Task
from videoscriptio.domain.media import Media
from videoscriptio.domain.options import CaptureMethod, ExtractionOptions
from videoscriptio.domain.segments import RawSegment
from videoscriptio.infrastructure.logging.events import LoggingJournal

MEDIA = Media("a", "v.mp4", "/x/v.mp4", 30_000, 320, 240, 0, True)
OPTIONS = ExtractionOptions(
    transcribe=False, method=CaptureMethod.INTERVAL, interval_ms=5000, skip_similar=False
)


class Reader:
    def __init__(self, fail_at=None, cancel_at=None, source=None, frame_ms=1):
        self.fail_at, self.cancel_at, self.source = fail_at, cancel_at, source
        self.frame_ms = frame_ms

    def read(self, media, at_ms, cancellation=None):
        if at_ms == self.cancel_at:
            self.source.request()
        cancellation.check()
        if at_ms == self.fail_at:
            raise VideoScriptioError(ErrorCode.ENGINE_FAILED)
        time = at_ms - at_ms % self.frame_ms
        return Frame(time, 1, 1, str(time).encode())


class Folder:
    id = "x"

    def __init__(self, free=10**12):
        self.files, self.free = {}, free

    def write(self, name, content):
        self.files[name] = content

    def ensure_space(self, needed):
        if needed > self.free:
            raise VideoScriptioError(ErrorCode.NO_SPACE)


class Images:
    """La huella es el tiempo del cuadro; se parecen los que distan menos de 6 s."""

    def reduce(self, png):
        return ReducedImage(b"jpg", png)

    def similar(self, first, second):
        return abs(int(first) - int(second)) < 6000


class Detector:
    def __init__(self, instants):
        self.instants = instants

    def detect(self, media, cancellation, on_progress):
        on_progress(1.0)
        return self.instants


class Sink(list):
    report = list.append


class Journal(list):
    def __init__(self):
        super().__init__()
        self.failures = []

    def record(self, event, *, job="", code="", elapsed_ms=None):
        self.append((event, job, code, elapsed_ms))

    def failure(self, error, *, job=""):
        self.failures.append((type(error), job))


def run(
    reader,
    options=OPTIONS,
    folder=None,
    source=None,
    previous=None,
    limits=None,
    voice=None,
    detector=None,
    journal=None,
):
    images = Images()
    store = StoreCapture(reader, images)
    extract = ExtractCaptures(store, detector, images, limits or CaptureLimits())
    sink = Sink()
    result = ProcessVideo(extract, voice, Journal() if journal is None else journal).execute(
        MEDIA, options, folder or Folder(), sink, source or CancellationSource(), previous
    )
    return result, sink


def test_the_acceptance_cadence():
    assert interval_instants(30_000, 5000) == [0, 5000, 10_000, 15_000, 20_000, 25_000]
    assert interval_instants(30_001, 5000)[-1] == 30_000


def test_completes_with_measured_progress():
    result, sink = run(Reader())
    assert [c.time_ms for c in result.captures] == [0, 5000, 10_000, 15_000, 20_000, 25_000]
    assert result.completed == {Task.CAPTURES}
    fractions = [p.fraction for p in sink]
    assert fractions == sorted(fractions)
    assert fractions[-1] == 1.0


def test_a_failure_keeps_what_was_done_and_can_be_retried():
    result, _ = run(Reader(fail_at=15_000))
    assert len(result.captures) == 3
    assert result.incidents == (Incident(Task.CAPTURES, ErrorCode.ENGINE_FAILED),)
    again, _ = run(Reader(), previous=result)
    assert len(again.captures) == 6
    assert not again.incidents


def test_cancelling_keeps_the_partial_result():
    source = CancellationSource()
    result, _ = run(Reader(cancel_at=10_000, source=source), source=source)
    assert result.cancelled
    assert len(result.captures) == 2
    assert Task.CAPTURES not in result.completed


def test_a_still_image_is_not_repeated():
    result, _ = run(Reader(frame_ms=12_000))
    assert [c.time_ms for c in result.captures] == [0, 12_000, 24_000]


@pytest.mark.parametrize(
    ("folder", "limits", "code"),
    [
        (Folder(free=10), None, ErrorCode.NO_SPACE),
        (Folder(), CaptureLimits(max_captures=5), ErrorCode.TOO_MANY_CAPTURES),
    ],
)
def test_limits_are_checked_before_starting(folder, limits, code):
    result, _ = run(Reader(), folder=folder, limits=limits)
    assert result.incidents[0].code is code
    assert folder.files == {}


def test_manual_starts_empty():
    result, _ = run(Reader(), ExtractionOptions(transcribe=False, method=CaptureMethod.MANUAL))
    assert result.captures == ()
    assert Task.CAPTURES in result.completed


class Voice:
    def __init__(self, segments=(), error=None, language="es"):
        self.segments, self.error, self.language = segments, error, language

    def execute(self, media, options, workspace, sink, cancellation, collect):
        for segment in self.segments:
            collect(segment)
        if self.error:
            raise VideoScriptioError(self.error)
        return self.language


BOTH = ExtractionOptions(method=CaptureMethod.INTERVAL, interval_ms=10_000, skip_similar=False)


def test_a_missing_model_does_not_lose_the_captures():
    result, _ = run(Reader(), BOTH, voice=Voice(error=ErrorCode.MODEL_MISSING))
    assert len(result.captures) == 3
    assert result.incidents == (Incident(Task.TRANSCRIPTION, ErrorCode.MODEL_MISSING),)
    again, _ = run(
        Reader(fail_at=0), BOTH, voice=Voice([RawSegment(0, 900, "hola")]), previous=result
    )
    assert len(again.captures) == 3  # no se repitieron: el lector habría fallado
    assert [s.text for s in again.segments] == ["hola"]


def test_an_interrupted_transcription_keeps_its_text():
    result, _ = run(Reader(), BOTH, voice=Voice([RawSegment(0, 900, "hola")], ErrorCode.CANCELLED))
    assert result.cancelled
    assert result.segments[0].text == "hola"


def test_silence_is_a_clear_state():
    result, _ = run(Reader(), BOTH, voice=Voice(language=None))
    assert result.silent
    assert not result.incidents


def times(result):
    return [capture.time_ms for capture in result.captures]


def test_the_similarity_filter_is_optional_and_only_looks_back_one():
    filtered = replace(OPTIONS, skip_similar=True)
    assert times(run(Reader(), filtered)[0]) == [0, 10_000, 20_000]
    assert len(run(Reader())[0].captures) == 6


def test_hybrid_joins_both_sources_without_near_duplicates():
    options = ExtractionOptions(
        transcribe=False, method=CaptureMethod.HYBRID, interval_ms=10_000, skip_similar=False
    )
    result, sink = run(Reader(), options, detector=Detector([0, 9000, 14_000]))
    origins = [(c.time_ms, c.origin) for c in result.captures]
    assert origins == [
        (0, CaptureOrigin.VISUAL),
        (9000, CaptureOrigin.VISUAL),
        (14_000, CaptureOrigin.VISUAL),
        (20_000, CaptureOrigin.INTERVAL),
    ]
    assert sink[0].stage == "detecting_changes"


def test_each_job_leaves_its_start_end_time_and_outcome():
    journal = Journal()
    run(Reader(), journal=journal)
    assert [event[:3] for event in journal] == [
        ("job_started", "x", ""),
        ("job_ended", "x", "ok"),
    ]
    assert journal[0][3] is None
    assert isinstance(journal[1][3], int)
    assert journal[1][3] >= 0


def test_the_journal_records_the_failure_code_and_the_cancellation():
    journal = Journal()
    run(Reader(fail_at=15_000), journal=journal)
    assert [event[:3] for event in journal[1:]] == [
        ("task_failed", "x", "engine_failed"),
        ("job_ended", "x", "engine_failed"),
    ]
    cancelled = Journal()
    source = CancellationSource()
    run(Reader(cancel_at=10_000, source=source), source=source, journal=cancelled)
    assert cancelled[-1][:3] == ("job_ended", "x", "cancelled")


class Exploding(Reader):
    """Falla con algo que la aplicación no tiene previsto, y con un mensaje que no debe salir."""

    def __init__(self, fail_at=0):
        super().__init__()
        self.explode_at = fail_at

    def read(self, media, at_ms, cancellation=None):
        if at_ms == self.explode_at:
            raise RuntimeError("/home/ana/clave-secreta.mp4")
        return super().read(media, at_ms, cancellation)


class ExplodingVoice:
    def __init__(self, segments=()):
        self.segments = segments

    def execute(self, media, options, workspace, sink, cancellation, collect):
        for segment in self.segments:
            collect(segment)
        raise KeyError("dijo algo privado")


def test_an_unexpected_failure_in_the_captures_still_transcribes_and_keeps_both():
    journal = Journal()
    voice = Voice([RawSegment(0, 900, "hola")])
    result, _ = run(Exploding(fail_at=20_000), BOTH, voice=voice, journal=journal)
    assert times(result) == [0, 10_000]
    assert [segment.text for segment in result.segments] == ["hola"]
    assert result.incidents == (Incident(Task.CAPTURES, ErrorCode.UNEXPECTED),)
    assert result.completed == {Task.TRANSCRIPTION}
    assert journal.failures == [(RuntimeError, "x")]
    assert [event[:3] for event in journal[1:]] == [
        ("task_failed", "x", "unexpected"),
        ("job_ended", "x", "unexpected"),
    ]


def test_an_unexpected_failure_in_the_transcription_keeps_the_captures_and_the_partial_text():
    journal = Journal()
    voice = ExplodingVoice([RawSegment(0, 900, "hola")])
    result, _ = run(Reader(), BOTH, voice=voice, journal=journal)
    assert times(result) == [0, 10_000, 20_000]
    assert [segment.text for segment in result.segments] == ["hola"]
    assert result.incidents == (Incident(Task.TRANSCRIPTION, ErrorCode.UNEXPECTED),)
    assert journal.failures == [(KeyError, "x")]


def test_a_retry_that_fails_earlier_does_not_take_away_what_was_already_obtained():
    voice = ExplodingVoice([RawSegment(0, 900, "uno"), RawSegment(1000, 1900, "dos")])
    first, _ = run(Reader(fail_at=20_000), BOTH, voice=voice)
    assert (len(first.captures), len(first.segments)) == (2, 2)
    again, _ = run(Exploding(fail_at=0), BOTH, voice=ExplodingVoice(), previous=first)
    assert again.captures == first.captures
    assert again.segments == first.segments
    assert len(again.incidents) == 2


def test_a_retry_that_gets_further_replaces_what_there_was():
    first, _ = run(Reader(fail_at=10_000), BOTH, voice=Voice([], ErrorCode.TRANSCRIPTION_FAILED))
    further = ExplodingVoice([RawSegment(0, 900, "hola")])
    again, _ = run(Exploding(fail_at=20_000), BOTH, voice=further, previous=first)
    assert times(again) == [0, 10_000]
    assert [segment.text for segment in again.segments] == ["hola"]


def test_an_interruption_of_the_program_is_recorded_and_not_swallowed():
    journal = Journal()

    class Interrupted(Reader):
        def read(self, media, at_ms, cancellation=None):
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run(Interrupted(), journal=journal)
    assert journal[-1][:3] == ("job_ended", "x", "unexpected")


def test_the_log_says_where_an_unexpected_failure_happened_and_never_what_it_said(caplog):
    caplog.set_level("INFO", "videoscriptio")
    images = Images()
    extract = ExtractCaptures(StoreCapture(Exploding(), images), None, images, CaptureLimits())
    ProcessVideo(extract, None, LoggingJournal()).execute(
        MEDIA, OPTIONS, Folder(), Sink(), CancellationSource()
    )
    failure = next(line for line in caplog.messages if line.startswith("unexpected_error"))
    # El lugar es el módulo del producto más profundo por donde pasó la falla.
    assert re.fullmatch(
        r"unexpected_error job=x type=RuntimeError "
        r"module=videoscriptio\.application\.captures\.store_capture line=\d+",
        failure,
    ), failure
    assert "secreta" not in caplog.text
    assert "/home" not in caplog.text


def test_the_log_of_a_job_carries_no_file_name_or_text(caplog):
    caplog.set_level("INFO", "videoscriptio")
    media = Media(
        "a", "clave-secreta.mp4", "/home/ana/clave-secreta.mp4", 30_000, 320, 240, 0, True
    )
    images = Images()
    extract = ExtractCaptures(StoreCapture(Reader(), images), None, images, CaptureLimits())
    ProcessVideo(extract, None, LoggingJournal()).execute(
        media, OPTIONS, Folder(), Sink(), CancellationSource()
    )
    assert len(caplog.messages) == 2
    assert caplog.messages[0] == "job_started job=x"
    assert re.fullmatch(r"job_ended job=x code=ok ms=\d+", caplog.messages[1])
    assert "secreta" not in caplog.text
    assert "/home" not in caplog.text


def test_merge_checks_both_neighbours():
    visual, interval = CaptureOrigin.VISUAL, CaptureOrigin.INTERVAL
    assert merge_instants([5000], [4000, 9000], 1500) == [(4000, visual), (9000, visual)]
    assert merge_instants([5000], [1000, 6000], 1500) == [(1000, visual), (6000, visual)]
    assert merge_instants([5000], [], 1500) == [(5000, interval)]
