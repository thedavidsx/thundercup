from __future__ import annotations

from videoscriptio.application.ports.media import MediaProbe, SourceValidator
from videoscriptio.domain.media import Media


class OpenVideo:
    """Valida el origen y solo entonces lo entrega al sondeo."""

    def __init__(self, validator: SourceValidator, probe: MediaProbe) -> None:
        self._validator = validator
        self._probe = probe

    def execute(self, source: str) -> Media:
        return self._probe.probe(self._validator.validate(source))
