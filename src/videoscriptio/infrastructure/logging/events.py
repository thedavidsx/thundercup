"""S09: registro con campos cerrados. Lo que no está en la lista no se puede escribir."""

from __future__ import annotations

import contextlib
import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

_LOGGER = logging.getLogger("videoscriptio")
_TOKEN = re.compile(r"^[a-z0-9_]{1,64}$")
# Nombres de clases y de módulos: identificadores con puntos, sin barras ni espacios.
_DOTTED = re.compile(r"^[A-Za-z_]\w{0,63}(\.[A-Za-z_]\w{0,63}){0,11}$", re.ASCII)
_PRODUCT = "videoscriptio."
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


def record(
    event: str,
    *,
    job: str = "",
    code: str = "",
    elapsed_ms: int | None = None,
    http: int | None = None,
) -> None:
    """Solo admite identificadores opacos; un texto o una ruta se registran como «invalid»."""
    fields = [event if _TOKEN.match(event) else "invalid"]
    for name, value in (("job", job), ("code", code)):
        if value:
            fields.append(f"{name}={value if _TOKEN.match(value) else 'invalid'}")
    if http is not None:
        fields.append(f"http={int(http)}")
    if elapsed_ms is not None:
        fields.append(f"ms={int(elapsed_ms)}")
    _LOGGER.info(" ".join(fields))


def record_failure(error: BaseException, *, job: str = "") -> None:
    """Tipo, módulo y línea de una falla no prevista.

    Recibe la excepción y no textos: así nadie puede pasarle un mensaje, que podría traer rutas
    o partes de la transcripción. Todo lo que escribe sale del código, no de los datos.
    """
    fields = ["unexpected_error"]
    if job:
        fields.append(f"job={job if _TOKEN.match(job) else 'invalid'}")
    kind = type(error)
    name = kind.__name__
    if kind.__module__ != "builtins":
        name = f"{kind.__module__}.{name}"
    fields.append(f"type={name if _DOTTED.match(name) else 'invalid'}")
    place = _place(error)
    if place:
        module, line = place
        fields.append(f"module={module if _DOTTED.match(module) else 'invalid'}")
        fields.append(f"line={int(line)}")
    _LOGGER.error(" ".join(fields))


def _place(error: BaseException) -> tuple[str, int] | None:
    """El punto más profundo dentro del producto; si la falla no pasó por él, donde se produjo."""
    deepest, ours = None, None
    trace = error.__traceback__
    while trace is not None:
        module = str(trace.tb_frame.f_globals.get("__name__", ""))
        deepest = (module, trace.tb_lineno)
        if module.startswith(_PRODUCT):
            ours = deepest
        trace = trace.tb_next
    return ours or deepest


class LoggingJournal:
    """Implementa el puerto JobJournal con el registro de eventos."""

    def record(
        self,
        event: str,
        *,
        job: str = "",
        code: str = "",
        elapsed_ms: int | None = None,
        http: int | None = None,
    ) -> None:
        record(event, job=job, code=code, elapsed_ms=elapsed_ms, http=http)

    def failure(self, error: BaseException, *, job: str = "") -> None:
        record_failure(error, job=job)
