"""Punto de entrada de videoscriptio-voz.exe, el proceso de voz que lanza la aplicación."""

import sys

from videoscriptio.infrastructure.transcription.worker import main

raise SystemExit(main(sys.argv[1:]))
