"""Punto de entrada de thundercup-voz.exe, el proceso de voz que lanza la aplicación."""

import sys

from thundercup.infrastructure.transcription.worker import main

raise SystemExit(main(sys.argv[1:]))
