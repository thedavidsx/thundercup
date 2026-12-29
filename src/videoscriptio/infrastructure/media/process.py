"""Único lugar que lanza FFmpeg y ffprobe: sin shell, con tiempo y salida acotados."""

from __future__ import annotations

import io
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import IO, cast

from videoscriptio.application.ports.jobs import Cancellation
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.infrastructure.media.containment import contain

_CHUNK = 64 * 1024
_POLL_S = 0.05
_STDERR_LIMIT = 256 * 1024
_KEPT_ENVIRONMENT = ("SYSTEMROOT", "SYSTEMDRIVE", "TEMP", "TMP", "TMPDIR", "LD_LIBRARY_PATH")


@dataclass(frozen=True, slots=True)
class ProcessOutput:
    stdout: bytes = field(repr=False)
    stderr: str = field(repr=False)


class _ErrorReader(threading.Thread):
    """Vacía stderr para no trabar al proceso; guarda solo el comienzo."""

    def __init__(self, pipe: IO[bytes]) -> None:
        super().__init__(daemon=True)
        self._pipe = pipe
        self._content = bytearray()

    def run(self) -> None:
        while chunk := self._pipe.read(_CHUNK):
            self._content += chunk[: max(0, _STDERR_LIMIT - len(self._content))]

    @property
    def text(self) -> str:
        return self._content.decode("utf-8", "replace")


class _Guard(threading.Thread):
    """Mata al proceso si vence el plazo o se pide cancelar, aunque nadie lea su salida."""

    def __init__(
        self,
        process: subprocess.Popen[bytes],
        timeout_s: float,
        cancellation: Cancellation | None,
        release: Callable[[], None],
    ) -> None:
        super().__init__(daemon=True)
        self._process = process
        self._deadline = time.monotonic() + timeout_s
        self._cancellation = cancellation
        self._release = release
        self.reason: ErrorCode | None = None

    def run(self) -> None:
        while True:
            try:
                self._process.wait(_POLL_S)
                return
            except subprocess.TimeoutExpired:
                if self._cancellation is not None and self._cancellation.requested:
                    self.reason = ErrorCode.CANCELLED
                elif time.monotonic() > self._deadline:
                    self.reason = ErrorCode.ENGINE_TIMEOUT
                if self.reason is not None:
                    # Con el Job cerrado muere también lo que el proceso lanzó. Si no, un hijo que
                    # comparte la salida la mantiene abierta y quien lee no termina nunca.
                    self._release()
                    self._process.kill()
                    self._process.wait()
                    return


def _environment() -> dict[str, str]:
    """Entorno mínimo: ni proxies ni variables del usuario llegan al decodificador."""
    return {key: os.environ[key] for key in _KEPT_ENVIRONMENT if key in os.environ}


class ProcessRunner:
    def __init__(self, max_memory: int = 4 * 1024**3) -> None:
        self._max_memory = max_memory

    def run(
        self,
        command: Sequence[str],
        *,
        timeout_s: float,
        max_output: int,
        cancellation: Cancellation | None = None,
    ) -> ProcessOutput:
        """Ejecuta y devuelve la salida completa, si no pasa de `max_output` bytes."""
        chunks: list[bytes] = []
        size = 0

        def keep(chunk: bytes) -> None:
            nonlocal size
            size += len(chunk)
            if size > max_output:
                raise VideoScriptioError(ErrorCode.MEDIA_LIMIT_EXCEEDED)
            chunks.append(chunk)

        stderr = self.stream(command, keep, timeout_s=timeout_s, cancellation=cancellation)
        return ProcessOutput(b"".join(chunks), stderr)

    def stream(
        self,
        command: Sequence[str],
        consume: Callable[[bytes], None],
        *,
        timeout_s: float,
        cancellation: Cancellation | None = None,
        chunk_size: int = _CHUNK,
        live: bool = False,
    ) -> str:
        """Entrega stdout en bloques de `chunk_size` (el último puede ser menor).

        Con `live` entrega lo que haya apenas llega, sin completar el bloque.
        Al volver, por éxito o por error, el proceso ya no existe.
        """
        if cancellation is not None:
            cancellation.check()
        try:
            process = subprocess.Popen(
                list(command),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=_environment(),
                # Sin ventana y con prioridad bajo lo normal: la interfaz responde primero.
                creationflags=0x08004000 if sys.platform == "win32" else 0,
            )
        except OSError as error:
            raise VideoScriptioError(ErrorCode.ENGINE_MISSING) from error
        release = contain(process.pid, self._max_memory)
        guard = _Guard(process, timeout_s, cancellation, release)
        # BufferedReader.read1 devuelve lo disponible; read espera a completar el bloque.
        output = cast(io.BufferedReader, process.stdout)
        read = output.read1 if live else output.read
        with process:
            errors = _ErrorReader(process.stderr)  # type: ignore[arg-type]
            errors.start()
            guard.start()
            try:
                while chunk := read(chunk_size):
                    consume(chunk)
                guard.join()
            finally:
                if process.poll() is None:
                    process.kill()
                guard.join()
                release()
                errors.join()
        if guard.reason is not None:
            raise VideoScriptioError(guard.reason)
        if process.returncode != 0:
            raise VideoScriptioError(ErrorCode.ENGINE_FAILED)
        return errors.text
