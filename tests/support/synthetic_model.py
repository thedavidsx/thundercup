"""Modelo Whisper en miniatura para ejercitar el motor real sin descargar nada.

Los pesos no salen de ningún entrenamiento: las capas suman cero y la proyección final asocia
cada token con el siguiente de una cadena fija. El motor hace todo su trabajo (lee el audio,
detecta voz, decodifica, aplica reglas de tiempo) y el texto que «reconoce» es siempre PHRASE.
CTranslate2 lo trata como modelo solo de inglés, así que no cubre la detección de idioma.
Sirve para probar la integración. No dice nada sobre la calidad de una transcripción ni sobre sus
tiempos por palabra.
"""

from __future__ import annotations

import json
from itertools import pairwise
from pathlib import Path

import numpy as np
from ctranslate2.specs import whisper_spec
from faster_whisper.tokenizer import _LANGUAGE_CODES
from tokenizers import AddedToken, Tokenizer, decoders, models, pre_tokenizers

PHRASE = "Hola, esto es una prueba."
WORDS = ["Hola", ",", "Ġesto", "Ġes", "Ġuna", "Ġprueba", "."]
SEGMENT_MS = 2000
PHRASE_FRAMES = SEGMENT_MS // 20  # cuadros del codificador (20 ms cada uno) que dura la frase
DEPTH = 64
VOCABULARY = 51865
EOT = 50257


def _tokens() -> list[str]:
    alphabet = sorted(pre_tokenizers.ByteLevel.alphabet())
    text = [*alphabet, *(word for word in WORDS if word not in alphabet)]
    text += [f"relleno{i}" for i in range(EOT - len(text))]
    special = ["<|endoftext|>", "<|startoftranscript|>"]
    special += [f"<|{code}|>" for code in _LANGUAGE_CODES if code != "yue"]
    special += [
        "<|translate|>", "<|transcribe|>", "<|startoflm|>", "<|startofprev|>", "<|nospeech|>",
        "<|notimestamps|>",
    ]  # fmt: skip
    special += [f"<|{i * 0.02:.2f}|>" for i in range(1501)]
    return [*text, *special]


def build(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    tokens = _tokens()
    assert len(tokens) == VOCABULARY
    ids = {token: index for index, token in enumerate(tokens)}
    chain = [
        "<|startoftranscript|>", "<|0.00|>", *WORDS,
        f"<|{SEGMENT_MS / 1000:.2f}|>", "<|endoftext|>",
    ]  # fmt: skip
    random = np.random.default_rng(7)
    embeddings = random.normal(size=(VOCABULARY, DEPTH)).astype(np.float32)
    projection = np.zeros((VOCABULARY, DEPTH), dtype=np.float32)
    for current, following in pairwise(chain):
        row = embeddings[ids[current]]
        projection[ids[following]] += (row - row.mean()) / row.std()

    spec = whisper_spec.WhisperSpec(1, 2, 1, 2)
    zeros = lambda *shape: np.zeros(shape, dtype=np.float32)  # noqa: E731
    encoder, decoder = spec.encoder, spec.decoder
    encoder.conv1.weight, encoder.conv1.bias = zeros(DEPTH, 80, 3), zeros(DEPTH)
    encoder.conv2.weight, encoder.conv2.bias = zeros(DEPTH, DEPTH, 3), zeros(DEPTH)
    # Con todo en cero la atención cruzada es uniforme: al pedir tiempos por palabra todas caen en
    # el mismo instante y el motor descarta el segmento (inicio igual a fin). Con cuadros
    # distintos las palabras salen con tiempos válidos. Siguen sin ser tiempos reales: este
    # modelo no mide nada del audio, así que las pruebas no deben apoyarse en ellos.
    frames = np.zeros((1500, DEPTH), dtype=np.float32)
    for frame in range(PHRASE_FRAMES):
        frames[frame] = embeddings[ids[chain[frame * len(chain) // PHRASE_FRAMES]]]
    encoder.position_encodings.encodings = frames
    decoder.position_encodings.encodings = zeros(448, DEPTH)
    decoder.embeddings.weight, decoder.projection.weight = embeddings, projection
    norms = [encoder.layer_norm, decoder.layer_norm]
    for layer in (encoder.layer[0], decoder.layer[0]):
        attentions = [layer.self_attention, getattr(layer, "attention", None)]
        for attention in filter(None, attentions):
            norms.append(attention.layer_norm)
            sizes = [3, 1] if attention is layer.self_attention else [1, 2, 1]
            for index, (linear, factor) in enumerate(zip(attention.linear, sizes, strict=True)):
                # Consultas y claves de la atención cruzada copian su entrada; la salida sigue en
                # cero, así que el texto que produce el modelo no cambia.
                weight = zeros(DEPTH * factor, DEPTH)
                if attention is not layer.self_attention and index < 2:
                    weight[:DEPTH] = np.eye(DEPTH, dtype=np.float32)
                linear.weight, linear.bias = weight, zeros(DEPTH * factor)
        norms.append(layer.ffn.layer_norm)
        layer.ffn.linear_0.weight, layer.ffn.linear_0.bias = (
            zeros(4 * DEPTH, DEPTH),
            zeros(4 * DEPTH),
        )
        layer.ffn.linear_1.weight, layer.ffn.linear_1.bias = zeros(DEPTH, 4 * DEPTH), zeros(DEPTH)
    for norm in norms:
        norm.gamma, norm.beta = np.ones(DEPTH, dtype=np.float32), zeros(DEPTH)
    spec.config.suppress_ids, spec.config.suppress_ids_begin = [], []
    spec.config.lang_ids = [ids[f"<|{code}|>"] for code in _LANGUAGE_CODES if code != "yue"]
    spec.config.alignment_heads = [(0, 0)]
    spec.register_vocabulary(tokens)
    spec.validate()
    spec.save(str(folder))

    bpe = Tokenizer(models.BPE(vocab={t: i for i, t in enumerate(tokens[:EOT])}, merges=[]))
    bpe.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    bpe.decoder = decoders.ByteLevel()
    bpe.add_special_tokens([AddedToken(token, special=True) for token in tokens[EOT:]])
    bpe.save(str(folder / "tokenizer.json"))
    config = json.loads((folder / "config.json").read_text("utf8"))
    (folder / "config.json").write_text(json.dumps(config), "utf8")
    return folder
