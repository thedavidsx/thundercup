"""S06: escribe en una carpeta temporal junto al destino y la publica completa."""

from __future__ import annotations

import contextlib
import hashlib
import os
import shutil
import tempfile
from pathlib import Path

from videoscriptio.application.exports.names import is_safe_part
from videoscriptio.application.ports.exports import FolderPlan, ManifestEntry, Published
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.infrastructure.filesystem.workspace import storage_error

_MAX_SUFFIX = 9999
_CHUNK = 1 << 20


def _failure(error: OSError) -> VideoScriptioError:
    full = storage_error(error).code is ErrorCode.NO_SPACE
    return VideoScriptioError(ErrorCode.NO_SPACE if full else ErrorCode.DESTINATION_NOT_WRITABLE)


def _free_name(destination: Path, name: str) -> str:
    """El primer nombre libre: «nombre», «nombre (2)»… Nunca uno que ya exista, ni como enlace."""
    for number in range(1, _MAX_SUFFIX):
        candidate = name if number == 1 else f"{name} ({number})"
        if not os.path.lexists(destination / candidate):
            return candidate
    raise VideoScriptioError(ErrorCode.DESTINATION_EXISTS)


def _create_destination(folder: Path) -> list[Path]:
    """Crea la carpeta elegida y lo que le falte. Devuelve lo creado, de afuera hacia adentro."""
    missing = [folder]
    while not missing[-1].parent.exists() and missing[-1].parent != missing[-1]:
        missing.append(missing[-1].parent)
    missing.reverse()
    created: list[Path] = []
    try:
        for part in missing:
            part.mkdir(exist_ok=True)
            created.append(part)
    except OSError as error:
        _remove_empty(created)
        raise _failure(error) from error
    return created


def _remove_empty(folders: list[Path]) -> None:
    for folder in reversed(folders):
        with contextlib.suppress(OSError):
            folder.rmdir()  # solo si quedó vacía: nunca borra contenido


class StagedFolder:
    def __init__(
        self, destination: Path, staging: Path, name: str, created: list[Path] | None = None
    ) -> None:
        self._destination = destination
        self._staging = staging
        self._name = name
        self._created = created or []  # carpetas que esta exportación hizo y debe deshacer
        self._written: list[str] = []

    def write(self, relative_path: str, content: bytes) -> None:
        parts = relative_path.split("/")
        if not all(is_safe_part(part) for part in parts):
            raise ValueError("ruta relativa inválida")
        target = self._staging.joinpath(*parts)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as handle:  # «x»: nunca pisa ni sigue un enlace
                handle.write(content)
        except OSError as error:
            target.unlink(missing_ok=True)
            if target.parent != self._staging:
                # Si era el primer archivo de `imagenes/`, no deja la carpeta vacía en lo publicado.
                with contextlib.suppress(OSError):
                    target.parent.rmdir()
            raise _failure(error) from error
        self._written.append(relative_path)

    def written(self) -> tuple[str, ...]:
        return tuple(sorted(self._written))

    def read(self, relative_path: str) -> bytes:
        if relative_path not in self._written:
            raise ValueError("archivo no escrito en esta exportación")
        try:
            return self._staging.joinpath(*relative_path.split("/")).read_bytes()
        except OSError as error:
            raise _failure(error) from error

    def mark(self) -> int:
        return len(self._written)

    def rollback(self, mark: int) -> None:
        for relative_path in reversed(self._written[mark:]):
            target = self._staging.joinpath(*relative_path.split("/"))
            target.unlink(missing_ok=True)
            with contextlib.suppress(OSError):
                target.parent.rmdir()  # solo si quedó vacía, como `imagenes/`
        del self._written[mark:]

    def publish(self) -> Published:
        manifest = tuple(self._entry(path) for path in sorted(self._written))
        for number in range(1, _MAX_SUFFIX):
            name = self._name if number == 1 else f"{self._name} ({number})"
            final = self._destination / name
            if os.path.lexists(final):
                continue
            try:
                # En Windows `rename` falla si el nombre existe; en Linux se comprobó arriba.
                self._staging.rename(final)
            except FileExistsError:
                continue
            except OSError as error:
                raise _failure(error) from error
            return Published(name, str(final), manifest)
        raise VideoScriptioError(ErrorCode.DESTINATION_EXISTS)

    def discard(self) -> None:
        shutil.rmtree(self._staging, ignore_errors=True)
        _remove_empty(self._created)  # el destino que creamos nosotros y quedó vacío, se va
        self._created = []

    def _entry(self, relative_path: str) -> ManifestEntry:
        digest = hashlib.sha256()
        size = 0
        with self._staging.joinpath(*relative_path.split("/")).open("rb") as handle:
            while chunk := handle.read(_CHUNK):
                digest.update(chunk)
                size += len(chunk)
        return ManifestEntry(relative_path, size, digest.hexdigest())


def _checked(destination: str, name: str) -> Path:
    folder = Path(destination)
    if not is_safe_part(name) or not folder.is_absolute():
        raise VideoScriptioError(ErrorCode.DESTINATION_NOT_WRITABLE)
    if folder.exists() and not folder.is_dir():
        raise VideoScriptioError(ErrorCode.DESTINATION_NOT_WRITABLE)
    return folder


class DestinationFolder:
    def plan(self, destination: str, name: str) -> FolderPlan:
        """Dónde quedaría la carpeta si se exportara ahora. No escribe nada."""
        folder = _checked(destination, name)
        exists = folder.is_dir()
        # Si el destino aún no existe se creará vacío: el nombre pedido está libre.
        final = _free_name(folder, name) if exists else name
        return FolderPlan(final, str(folder / final), final != name, not exists)

    def stage(self, destination: str, name: str) -> StagedFolder:
        folder = _checked(destination, name)
        # La carpeta por defecto no existe en un equipo nuevo: se crea al exportar.
        created = [] if folder.is_dir() else _create_destination(folder)
        try:
            staging = Path(tempfile.mkdtemp(prefix=".videoscriptio-", dir=folder))
        except OSError as error:
            _remove_empty(created)
            raise _failure(error) from error
        return StagedFolder(folder, staging, name, created)
