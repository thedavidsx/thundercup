"""Único módulo que usa la red, y solo cuando la persona acepta descargar el modelo."""

from __future__ import annotations

import http.client
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import IO

from videoscriptio.domain.errors import ErrorCode, VideoScriptioError

_CHUNK = 256 * 1024
_TIMEOUT_S = 30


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


class HttpsDownloader:
    def __init__(self) -> None:
        # Se arma a mano para que no queden manejadores de http:, ftp: ni file:.
        self._opener = urllib.request.OpenerDirector()
        for handler in (
            urllib.request.ProxyHandler(),
            urllib.request.HTTPSHandler(),
            urllib.request.HTTPDefaultErrorHandler(),
            urllib.request.HTTPErrorProcessor(),
            _HttpsOnly(),
        ):
            self._opener.add_handler(handler)

    def fetch(self, url: str, consume: Callable[[bytes], None]) -> None:
        if not url.startswith("https://"):
            raise VideoScriptioError(ErrorCode.DOWNLOAD_FAILED)
        request = urllib.request.Request(  # noqa: S310 - el esquema se revisó arriba
            url, headers={"User-Agent": "VideoScriptio"}
        )
        try:
            response = self._opener.open(request, timeout=_TIMEOUT_S)
            if response is None:
                raise VideoScriptioError(ErrorCode.DOWNLOAD_FAILED)
            with response:
                while chunk := response.read(_CHUNK):
                    consume(chunk)
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError,
                ConnectionError) as error:  # fmt: skip
            raise VideoScriptioError(ErrorCode.DOWNLOAD_FAILED) from error
