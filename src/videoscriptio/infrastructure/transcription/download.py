"""Único módulo que usa la red, y solo cuando la persona acepta descargar el modelo."""

from __future__ import annotations

import http.client
import ssl
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import IO

from videoscriptio.domain.errors import ErrorCode, VideoScriptioError

_CHUNK = 256 * 1024
_TIMEOUT_S = 30
_PARTIAL = 206
_RANGE_REFUSED = 416


class _HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: http.client.HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        if not newurl.lower().startswith("https://"):
            raise urllib.error.URLError("redirección sin cifrar")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _failure(error: Exception) -> VideoScriptioError:
    """De qué fue la falla. El detalle del sistema no sale de aquí: puede traer direcciones."""
    if isinstance(error, urllib.error.HTTPError):
        error.close()
        return VideoScriptioError(ErrorCode.DOWNLOAD_HTTP, error.code)
    cause = error.reason if isinstance(error, urllib.error.URLError) else error
    if isinstance(cause, ssl.SSLCertVerificationError):
        return VideoScriptioError(ErrorCode.DOWNLOAD_CERTIFICATE)
    # Un corte a media lectura llega como SSLEOFError; los demás errores de TLS no son de red.
    if isinstance(cause, ssl.SSLError) and not isinstance(cause, ssl.SSLEOFError):
        return VideoScriptioError(ErrorCode.DOWNLOAD_FAILED)
    if isinstance(cause, (OSError, http.client.IncompleteRead)):
        return VideoScriptioError(ErrorCode.DOWNLOAD_OFFLINE)
    return VideoScriptioError(ErrorCode.DOWNLOAD_FAILED)


class HttpsDownloader:
    def __init__(self) -> None:
        # Se arma a mano para que no queden manejadores de http:, ftp: ni file:.
        self._opener = urllib.request.OpenerDirector()
        for handler in (
            urllib.request.ProxyHandler(),
            urllib.request.HTTPSHandler(),  # comprueba siempre el certificado
            urllib.request.HTTPDefaultErrorHandler(),
            urllib.request.HTTPErrorProcessor(),
            _HttpsOnly(),
        ):
            self._opener.add_handler(handler)

    def fetch(
        self,
        url: str,
        consume: Callable[[bytes], None],
        offset: int = 0,
        restart: Callable[[], None] = lambda: None,
    ) -> None:
        """Entrega el archivo desde el byte `offset`.

        Si el servidor no sirve desde ahí, llama a `restart` y lo entrega desde el principio. Lo que
        lance `consume` pasa tal cual: un disco lleno no es una falla de red.
        """
        if not url.startswith("https://"):
            raise VideoScriptioError(ErrorCode.DOWNLOAD_FAILED)
        response = self._open(url, offset)
        if offset and not (response and _continues(response, offset)):
            restart()
            if response is None or response.status == _PARTIAL:  # entregaría otro tramo
                if response is not None:
                    response.close()
                response = self._open(url, 0)
        if response is None:
            raise VideoScriptioError(ErrorCode.DOWNLOAD_FAILED)
        with response:
            while True:
                try:
                    chunk = response.read(_CHUNK)
                except (OSError, http.client.HTTPException) as error:
                    raise _failure(error) from error
                if not chunk:
                    break
                consume(chunk)
            if response.length:  # se cerró antes de lo anunciado: `read` no lo avisa
                raise VideoScriptioError(ErrorCode.DOWNLOAD_OFFLINE)

    def _open(self, url: str, offset: int) -> http.client.HTTPResponse | None:
        """None si el servidor rechazó el tramo pedido."""
        headers = {"User-Agent": "VideoScriptio"}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        request = urllib.request.Request(  # noqa: S310 - `fetch` ya revisó el esquema
            url, headers=headers
        )
        try:
            response: http.client.HTTPResponse | None = self._opener.open(
                request, timeout=_TIMEOUT_S
            )
        except urllib.error.HTTPError as error:
            if offset and error.code == _RANGE_REFUSED:
                error.close()
                return None
            raise _failure(error) from error
        except (OSError, http.client.HTTPException) as error:
            raise _failure(error) from error
        if response is None:
            raise VideoScriptioError(ErrorCode.DOWNLOAD_FAILED)
        return response


def _continues(response: http.client.HTTPResponse, offset: int) -> bool:
    return response.status == _PARTIAL and response.headers.get("Content-Range", "").startswith(
        f"bytes {offset}-"
    )
