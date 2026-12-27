"""Puertos de escritura."""

from __future__ import annotations

from typing import Protocol


class FolderMemory(Protocol):
    """Recuerda entre sesiones la carpeta de destino que eligió la persona."""

    def recall(self) -> str:
        """La carpeta recordada, o vacío si no hay o ya no se puede usar."""
        ...

    def remember(self, folder: str) -> None: ...


class WindowMemory(Protocol):
    """Recuerda entre sesiones el tamaño y la posición de la ventana, como un texto opaco."""

    def recall(self) -> str:
        """Lo último guardado, o vacío. Es un dato sin confianza: quien lo lee lo valida."""
        ...

    def remember(self, value: str) -> None: ...


class ThemeMemory(Protocol):
    """Recuerda entre sesiones el tema que eligió la persona, como un texto opaco."""

    def recall(self) -> str:
        """Lo último guardado, o vacío. Es un dato sin confianza: quien lo lee lo valida."""
        ...

    def remember(self, value: str) -> None: ...


class FileWriter(Protocol):
    def write_new(self, destination: str, content: bytes) -> str:
        """Publica un archivo completo sin pisar otro. Devuelve la ruta que usó."""
        ...
