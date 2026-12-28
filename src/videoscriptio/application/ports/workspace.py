from __future__ import annotations

from typing import Protocol


class Workspace(Protocol):
    """Carpeta privada de un trabajo. Los nombres son simples, sin carpetas."""

    @property
    def id(self) -> str: ...

    def write(self, name: str, content: bytes) -> None: ...

    def path(self, name: str) -> str: ...

    def read(self, name: str) -> bytes: ...

    def remove(self, name: str) -> None: ...

    def ensure_space(self, needed: int) -> None:
        """Lanza NO_SPACE si no caben `needed` bytes más un margen."""
        ...

    def discard(self) -> None: ...


class WorkspaceProvider(Protocol):
    def create(self) -> Workspace: ...

    def recover(self) -> int:
        """Borra restos propios de ejecuciones caídas. Devuelve cuántos trabajos limpió."""
        ...
