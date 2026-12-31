from __future__ import annotations

import contextlib
import json
from pathlib import Path


class JsonPreferences:
    """Pares de texto en un archivo. Si está dañado o no se puede escribir, se sigue sin él."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def _read(self) -> dict[str, str]:
        try:
            values = json.loads(self._path.read_text("utf8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(values, dict):
            return {}
        return {str(k): v for k, v in values.items() if isinstance(v, str)}

    def get(self, key: str) -> str:
        return self._read().get(key, "")

    def set(self, key: str, value: str) -> None:
        values = self._read() | {key: value}
        partial = self._path.with_suffix(".parcial")
        with contextlib.suppress(OSError):
            self._path.parent.mkdir(parents=True, exist_ok=True)
            partial.write_text(json.dumps(values, ensure_ascii=False, indent=2), "utf8")
            partial.replace(self._path)


class RememberedFolder:
    """La carpeta de destino elegida. El archivo de preferencias no es de confianza.

    Solo se recuerda una carpeta local, absoluta y existente: nunca una ruta de red ni una
    relativa, aunque alguien edite el archivo.
    """

    _KEY = "output_dir"

    def __init__(self, preferences: JsonPreferences) -> None:
        self._preferences = preferences

    def recall(self) -> str:
        value = self._preferences.get(self._KEY)
        path = Path(value)
        usable = value and path.is_absolute() and not value.startswith(("\\\\", "//"))
        return value if usable and path.is_dir() else ""

    def remember(self, folder: str) -> None:
        self._preferences.set(self._KEY, folder)


class RememberedTheme:
    """La clave del tema elegida, como un texto corto. Quien la usa decide si existe."""

    _KEY = "theme"
    _MAX = 32

    def __init__(self, preferences: JsonPreferences) -> None:
        self._preferences = preferences

    def recall(self) -> str:
        value = self._preferences.get(self._KEY)
        return value if len(value) <= self._MAX else ""

    def remember(self, value: str) -> None:
        self._preferences.set(self._KEY, value[: self._MAX])


class RememberedIgnoredFolder:
    """La carpeta de FFmpeg de la que ya se avisó. Solo se usa para no repetir el aviso."""

    _KEY = "ignored_ffmpeg_folder"

    def __init__(self, preferences: JsonPreferences) -> None:
        self._preferences = preferences

    def recall(self) -> str:
        return self._preferences.get(self._KEY)

    def remember(self, folder: str) -> None:
        self._preferences.set(self._KEY, folder)


class RememberedWindow:
    """Tamaño y posición de la ventana como un texto corto. Quien lo usa lo valida."""

    _KEY = "window"
    _MAX = 120

    def __init__(self, preferences: JsonPreferences) -> None:
        self._preferences = preferences

    def recall(self) -> str:
        value = self._preferences.get(self._KEY)
        return value if len(value) <= self._MAX else ""

    def remember(self, value: str) -> None:
        self._preferences.set(self._KEY, value[: self._MAX])
