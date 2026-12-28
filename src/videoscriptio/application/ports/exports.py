"""Puertos de la exportación."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from videoscriptio.application.exports.document import ExportDocument, ExportFormat, ExportWarning


class ImageSource(Protocol):
    """La carpeta privada del trabajo: las capturas y los temporales que un exportador necesite."""

    def read(self, name: str) -> bytes:
        """El PNG original de una captura, por su nombre en el área de trabajo."""
        ...

    def write(self, name: str, content: bytes) -> None:
        """Deja un temporal. Quien lo escribe lo borra con `remove`."""
        ...

    def path(self, name: str) -> str: ...

    def remove(self, name: str) -> None: ...


@dataclass(frozen=True, slots=True)
class ManifestEntry:
    """`path` es relativa a la carpeta exportada y usa «/»."""

    path: str
    size: int
    sha256: str


@dataclass(frozen=True, slots=True)
class Published:
    """`folder` es la ruta real, para abrirla; no va en el manifiesto ni en el registro."""

    folder_name: str
    folder: str
    manifest: tuple[ManifestEntry, ...]


@dataclass(frozen=True, slots=True)
class FolderPlan:
    """Dónde quedaría la carpeta si se exportara ahora. `folder` es la ruta real, solo para mostrar.

    `renamed`: el nombre pedido ya existía y se usará otro. `creates_destination`: la carpeta de
    destino aún no existe y se creará al exportar.
    """

    folder_name: str
    folder: str
    renamed: bool
    creates_destination: bool


class StagedExport(Protocol):
    """Carpeta temporal junto al destino. Nada es visible hasta `publish`."""

    def write(self, relative_path: str, content: bytes) -> None: ...

    def written(self) -> tuple[str, ...]:
        """Rutas relativas escritas hasta ahora y no deshechas, en orden alfabético."""
        ...

    def read(self, relative_path: str) -> bytes:
        """Lee un archivo ya escrito en esta carpeta temporal."""
        ...

    def mark(self) -> int:
        """Punto al que volver si un formato falla a medias."""
        ...

    def rollback(self, mark: int) -> None: ...

    def publish(self) -> Published:
        """Publica la carpeta completa. Si el nombre existe usa «nombre (2)»."""
        ...

    def discard(self) -> None: ...


class OutputFolder(Protocol):
    def plan(self, destination: str, name: str) -> FolderPlan:
        """Resuelve el nombre final sin escribir nada. Si el destino no sirve, lanza
        DESTINATION_NOT_WRITABLE."""
        ...

    def stage(self, destination: str, name: str) -> StagedExport:
        """Prepara la escritura. Si el destino no existe lo crea (y lo deshace si no se publica)."""
        ...


class Exporter(Protocol):
    format: ExportFormat

    def export(
        self, document: ExportDocument, images: ImageSource, staged: StagedExport
    ) -> Sequence[ExportWarning] | None:
        """Escribe sus archivos. Lanza VideoScriptioError si no puede dejarlos bien.

        Devuelve avisos si lo escrito no es del todo fiel al documento."""
        ...
