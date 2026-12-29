"""Proceso de voz con un motor lento que nunca puntúa: para probar la cancelación de verdad.

Se lanza igual que el proceso de voz del producto (`<audio> <modelo> <ajustes.json>`), pero le pone
al worker un motor simulado que tarda 0,2 s por segmento y nunca escribe un signo final. Con
continuidad y ejemplo eso lo mantiene reintentando tramos secos, que es lo más largo que puede
hacer el worker sin entregar nada.
"""

import sys
import time
from types import SimpleNamespace

import faster_whisper

from videoscriptio.infrastructure.transcription.worker import main

RATE = 16_000


class SlowEngine:
    model = SimpleNamespace(is_multilingual=True)
    hf_tokenizer = SimpleNamespace(
        encode=lambda text, add_special_tokens: SimpleNamespace(ids=text.split())
    )

    def transcribe(self, samples, **_options):
        seconds = len(samples) / RATE

        def speak():
            at, n = 0.0, 0
            while at + 4 <= seconds:
                time.sleep(0.2)
                words = [
                    SimpleNamespace(word=f" w{n}x{i}", start=at + i * 0.5, end=at + i * 0.5 + 0.4)
                    for i in range(8)
                ]
                yield SimpleNamespace(
                    text="".join(w.word for w in words),
                    start=at,
                    end=at + 3.9,
                    words=words,
                    no_speech_prob=0.0,
                    avg_logprob=-0.2,
                )
                at, n = at + 4, n + 1

        return speak(), SimpleNamespace(language="es")


faster_whisper.WhisperModel = lambda *_args, **_options: SlowEngine()  # type: ignore[assignment,misc]
raise SystemExit(main(sys.argv[1:]))
