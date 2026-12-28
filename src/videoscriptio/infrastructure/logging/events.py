"""S09: registro con campos cerrados. Lo que no está en la lista no se puede escribir."""

from __future__ import annotations

import contextlib
import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

_LOGGER = logging.getLogger("videoscriptio")
_TOKEN = re.compile(r"^[a-z0-9_]{1,64}$")
_FILE_LIMIT = 256 * 1024


def log_to_file(path: Path) -> logging.Handler | None:
    """Deja los eventos en un archivo local de tamaño acotado (tres archivos como máximo).

    Si no se puede escribir se sigue sin registro: no es motivo para impedir el trabajo.
    Solo escucha a «videoscriptio»: lo que escriban otras bibliotecas no entra.
    """
    with contextlib.suppress(OSError):
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(path, maxBytes=_FILE_LIMIT, backupCount=2, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        _LOGGER.addHandler(handler)
        _LOGGER.setLevel(logging.INFO)
        return handler
    return None


def record(event: str, *, job: str = "", code: str = "", elapsed_ms: int | None = None) -> None:
    """Solo admite identificadores opacos; un texto o una ruta se registran como «invalid»."""
    fields = [event if _TOKEN.match(event) else "invalid"]
    for name, value in (("job", job), ("code", code)):
        if value:
            fields.append(f"{name}={value if _TOKEN.match(value) else 'invalid'}")
    if elapsed_ms is not None:
        fields.append(f"ms={int(elapsed_ms)}")
    _LOGGER.info(" ".join(fields))


class LoggingJournal:
    """Implementa el puerto JobJournal con el registro de eventos."""

    def record(
        self, event: str, *, job: str = "", code: str = "", elapsed_ms: int | None = None
    ) -> None:
        record(event, job=job, code=code, elapsed_ms=elapsed_ms)
