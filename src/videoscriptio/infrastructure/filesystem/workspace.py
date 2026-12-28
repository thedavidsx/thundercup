"""S05: una carpeta privada por trabajo, dentro de la carpeta de datos de VideoScriptio."""

from __future__ import annotations

import errno
import re
import shutil
import uuid
from pathlib import Path
from typing import IO

from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.infrastructure.filesystem.locks import try_lock

_JOB = re.compile(r"^job-[0-9a-f]{32}$")
_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,79}\.[a-z0-9]{1,8}$")
_LOCK = "propio.lock"
FREE_MARGIN = 200 * 1024 * 1024


def storage_error(error: OSError) -> VideoScriptioError:
    full = error.errno in (errno.ENOSPC, errno.EDQUOT) if hasattr(errno, "EDQUOT") else False
    # 112: ERROR_DISK_FULL en Windows.
    full = full or error.errno == errno.ENOSPC or getattr(error, "winerror", None) == 112
    return VideoScriptioError(ErrorCode.NO_SPACE if full else ErrorCode.WORKSPACE_FAILED)


class JobWorkspace:
    def __init__(self, folder: Path, lock: IO[bytes]) -> None:
        self._folder = folder
        self._lock = lock

    @property
    def id(self) -> str:
        return self._folder.name.removeprefix("job-")

    def path(self, name: str) -> str:
        if not _NAME.match(name):
            raise ValueError("nombre interno inválido")
        return str(self._folder / name)

    def write(self, name: str, content: bytes) -> None:
        target = Path(self.path(name))
        partial = target.with_suffix(".parcial")
        self.ensure_space(len(content))
        try:
            partial.write_bytes(content)
            partial.replace(target)
        except OSError as error:
            partial.unlink(missing_ok=True)
            raise storage_error(error) from error

    def read(self, name: str) -> bytes:
        try:
            return Path(self.path(name)).read_bytes()
        except OSError as error:
            raise storage_error(error) from error

    def remove(self, name: str) -> None:
        Path(self.path(name)).unlink(missing_ok=True)

    def ensure_space(self, needed: int) -> None:
        try:
            free = shutil.disk_usage(self._folder).free
        except OSError as error:
            raise storage_error(error) from error
        if free < needed + FREE_MARGIN:
            raise VideoScriptioError(ErrorCode.NO_SPACE)

    def discard(self) -> None:
        self._lock.close()
        # rmtree no entra en enlaces ni en uniones de Windows: borra el enlace, no su destino.
        shutil.rmtree(self._folder, ignore_errors=True)


class WorkspaceRoot:
    def __init__(self, root: Path) -> None:
        self._root = root

    def create(self) -> JobWorkspace:
        folder = self._root / f"job-{uuid.uuid4().hex}"
        try:
            self._root.mkdir(parents=True, exist_ok=True)
            folder.mkdir(mode=0o700)
            lock = (folder / _LOCK).open("w+b")
        except OSError as error:
            raise storage_error(error) from error
        if not try_lock(lock):
            lock.close()
            raise VideoScriptioError(ErrorCode.WORKSPACE_FAILED)
        return JobWorkspace(folder, lock)

    def recover(self) -> int:
        if self._root.is_symlink() or not self._root.is_dir():
            return 0
        cleaned = 0
        for folder in self._root.iterdir():
            if not _JOB.match(folder.name) or folder.is_symlink() or not folder.is_dir():
                continue
            marker = folder / _LOCK
            if marker.is_symlink() or not marker.is_file():
                continue
            try:
                with marker.open("r+b") as handle:
                    abandoned = try_lock(handle)
            except OSError:
                continue
            if abandoned:
                shutil.rmtree(folder, ignore_errors=True)
                cleaned += 1
        return cleaned
