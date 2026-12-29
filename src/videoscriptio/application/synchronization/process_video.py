from __future__ import annotations

import time
from collections.abc import Callable

from videoscriptio.application.captures.extract_captures import ExtractCaptures
from videoscriptio.application.ports.jobs import Cancellation, JobJournal, ProgressSink
from videoscriptio.application.ports.workspace import Workspace
from videoscriptio.application.transcription.transcribe_video import TranscribeVideo
from videoscriptio.domain.captures import Capture
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.job import Incident, JobResult, Task
from videoscriptio.domain.media import Media
from videoscriptio.domain.options import ExtractionOptions
from videoscriptio.domain.segments import RawSegment, Segment, normalize


class ProcessVideo:
    """Ejecuta las tareas elegidas. La falla de una no bota lo que logró otra.

    Las capturas van primero porque suelen terminar antes: si la transcripción se cancela a
    mitad de camino, ya hay algo que revisar.

    Una falla no prevista también es un incidente de su tarea: la otra sigue y lo obtenido se
    conserva. Queda registrada siempre, para que no tape un defecto.

    S09: deja constancia de cada trabajo con su inicio, su fin, el tiempo y el código con que
    terminó. De una falla no prevista, además, su tipo y dónde ocurrió. Nada más: ni nombres de
    archivo ni texto del video.
    """

    def __init__(
        self,
        extract_captures: ExtractCaptures,
        transcribe: TranscribeVideo,
        journal: JobJournal,
    ) -> None:
        self._extract_captures = extract_captures
        self._transcribe = transcribe
        self._journal = journal

    def execute(
        self,
        media: Media,
        options: ExtractionOptions,
        workspace: Workspace,
        sink: ProgressSink,
        cancellation: Cancellation,
        previous: JobResult | None = None,
    ) -> JobResult:
        """Con `previous` reintenta solo lo que no había terminado."""
        started = time.monotonic()

        def elapsed_ms() -> int:
            return round((time.monotonic() - started) * 1000)

        self._journal.record("job_started", job=workspace.id)
        try:
            result = self._run(media, options, workspace, sink, cancellation, previous)
        except BaseException:
            self._journal.record(
                "job_ended", job=workspace.id, code=ErrorCode.UNEXPECTED, elapsed_ms=elapsed_ms()
            )
            raise
        for incident in result.incidents:
            self._journal.record("task_failed", job=workspace.id, code=incident.code)
        self._journal.record(
            "job_ended", job=workspace.id, code=_outcome(result), elapsed_ms=elapsed_ms()
        )
        return result

    def _run(
        self,
        media: Media,
        options: ExtractionOptions,
        workspace: Workspace,
        sink: ProgressSink,
        cancellation: Cancellation,
        previous: JobResult | None,
    ) -> JobResult:
        result = previous or JobResult()
        done = set(result.completed)
        incidents: list[Incident] = []
        cancelled = False

        def attempt(task: Task, work: Callable[[], None]) -> None:
            nonlocal cancelled
            try:
                cancellation.check()
                work()
                done.add(task)
            except VideoScriptioError as error:
                if error.code is ErrorCode.CANCELLED:
                    cancelled = True
                else:
                    incidents.append(Incident(task, error.code))
            except Exception as error:
                self._journal.failure(error, job=workspace.id)
                incidents.append(Incident(task, ErrorCode.UNEXPECTED))

        captures: list[Capture] = list(result.captures)
        if options.captures and Task.CAPTURES not in done:
            captures.clear()
            attempt(
                Task.CAPTURES,
                lambda: self._extract_captures.execute(
                    media, options, workspace, sink, cancellation, captures.append
                ),
            )
            # Un reintento que no llega tan lejos como el intento anterior no le quita nada.
            if Task.CAPTURES not in done and len(captures) < len(result.captures):
                captures = list(result.captures)

        segments, language = result.segments, result.language
        if transcribes(options, result):
            raw: list[RawSegment] = []

            def transcribe() -> None:
                nonlocal language
                language = self._transcribe.execute(
                    media, options, workspace, sink, cancellation, raw.append
                )

            attempt(Task.TRANSCRIPTION, transcribe)
            heard = normalize(raw, media.duration_ms)
            if Task.TRANSCRIPTION in done or _reach(heard) >= _reach(result.segments):
                segments = heard

        return JobResult(
            tuple(captures), segments, language, frozenset(done), tuple(incidents), cancelled
        )


def transcribes(options: ExtractionOptions, previous: JobResult) -> bool:
    """Si, partiendo de `previous`, se va a transcribir: se pidió y todavía no terminó."""
    return options.transcribe and Task.TRANSCRIPTION not in previous.completed


def _reach(segments: tuple[Segment, ...]) -> int:
    """Hasta qué instante del video llega el texto."""
    return max((segment.end_ms for segment in segments), default=0)


def _outcome(result: JobResult) -> str:
    """Cómo terminó el trabajo: lo último que decidió la persona manda sobre las fallas."""
    if result.cancelled:
        return ErrorCode.CANCELLED
    if result.incidents:
        return result.incidents[0].code
    return "ok"
