"""Lector mínimo de PDF para las pruebas: texto por página con el mapa ToUnicode de ReportLab.

No es un lector general: entiende lo que escribe ReportLab (flujos ASCII85 + Flate, fuentes TrueType
de un byte con ToUnicode, cadenas literales con escapes octales) y nada más. Existe para no sumar
una dependencia solo para probar.
"""

from __future__ import annotations

import base64
import re
import zlib

_OBJECT = re.compile(rb"(\d+) 0 obj\s*(.*?)\s*endobj", re.DOTALL)
_STREAM = re.compile(rb"^(.*?)\s*stream\r?\n(.*?)endstream", re.DOTALL)
_FONT_REF = re.compile(rb"/(F\d+(?:\+\d+)?) (\d+) 0 R")
_TO_UNICODE = re.compile(rb"/ToUnicode (\d+) 0 R")
_CHAR = re.compile(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>")
_RANGE = re.compile(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>")
_TOKEN = re.compile(
    rb"/(?P<font>F\d+(?:\+\d+)?) [\d.]+ Tf"
    rb"|\((?P<literal>(?:[^()\\]|\\.)*)\)\s*Tj"
    rb"|<(?P<hex>[0-9A-Fa-f]*)>\s*Tj"
    rb"|(?P<newline>T\*|^BT\b)",  # cada objeto de texto (el tiempo y el párrafo) abre una línea
    re.DOTALL | re.MULTILINE,
)
_ESCAPE = re.compile(rb"\\([0-7]{1,3}|.)", re.DOTALL)
_SIMPLE = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}


def _objects(data: bytes) -> dict[int, tuple[bytes, bytes]]:
    result: dict[int, tuple[bytes, bytes]] = {}
    for number, body in _OBJECT.findall(data):
        match = _STREAM.match(body)
        head, raw = (match.group(1), match.group(2)) if match else (body, b"")
        if match:
            if b"ASCII85Decode" in head:
                raw = base64.a85decode(raw.strip().removesuffix(b"~>"))
            if b"FlateDecode" in head:
                raw = zlib.decompressobj().decompress(raw)  # tolera el salto antes de endstream
        result[int(number)] = (head, raw)
    return result


def _cmap(raw: bytes) -> dict[int, str]:
    mapping: dict[int, str] = {}
    for block in re.findall(rb"beginbfchar(.*?)endbfchar", raw, re.DOTALL):
        for code, target in _CHAR.findall(block):
            mapping[int(code, 16)] = chr(int(target, 16))
    for block in re.findall(rb"beginbfrange(.*?)endbfrange", raw, re.DOTALL):
        for low, high, target in _RANGE.findall(block):
            for offset, code in enumerate(range(int(low, 16), int(high, 16) + 1)):
                mapping[code] = chr(int(target, 16) + offset)
    return mapping


def _literal(text: bytes) -> bytes:
    def replace(match: re.Match[bytes]) -> bytes:
        token = match.group(1)
        if token[:1].isdigit():
            return bytes([int(token, 8) & 255])
        return _SIMPLE.get(token, token)

    return _ESCAPE.sub(replace, text)


def page_texts(data: bytes) -> list[str]:
    """Una cadena por página; cada línea del PDF va en su propia línea."""
    objects = _objects(data)
    fonts: dict[bytes, dict[int, str]] = {}
    for head, _raw in objects.values():
        for name, number in _FONT_REF.findall(head):
            found = _TO_UNICODE.search(objects[int(number)][0])
            if found:
                fonts[name] = _cmap(objects[int(found.group(1))][1])
    pages = []
    for _, (_head, raw) in sorted(objects.items()):
        if b"BT" not in raw or b" Tf" not in raw:
            continue
        lines: list[str] = [""]
        mapping: dict[int, str] = {}
        for token in _TOKEN.finditer(raw):
            if token.group("font"):
                mapping = fonts.get(token.group("font"), {})
            elif token.group("newline"):
                lines.append("")
            else:
                if token.group("hex") is not None:
                    codes = bytes.fromhex(token.group("hex").decode())
                else:
                    codes = _literal(token.group("literal"))
                lines[-1] += "".join(mapping.get(code, "�") for code in codes)
        pages.append("\n".join(line for line in lines if line))
    return pages


_LAYOUT = re.compile(
    rb"(?P<q>^q$)|(?P<Q>^Q$)"
    rb"|1 0 0 1 (?P<cx>[-\d.]+) [-\d.]+ cm"
    rb"|^BT 1 0 0 1 (?P<tx>[-\d.]+) [-\d.]+ Tm"
    rb"|/(?P<font>F\d+(?:\+\d+)?) [\d.]+ Tf"
    rb"|\((?P<literal>(?:[^()\\]|\\.)*)\)\s*Tj"
    rb"|(?P<newline>T\*)",
    re.DOTALL | re.MULTILINE,
)


def positioned_lines(data: bytes) -> list[tuple[float, str]]:
    """(x en puntos, texto) de cada línea dibujada, en el orden del PDF.

    Solo entiende lo que ReportLab escribe para texto con `Tm` y `cm` de traslación: sirve para
    comprobar en qué columna cae cada línea.
    """
    objects = _objects(data)
    fonts: dict[bytes, dict[int, str]] = {}
    for head, _raw in objects.values():
        for name, number in _FONT_REF.findall(head):
            found = _TO_UNICODE.search(objects[int(number)][0])
            if found:
                fonts[name] = _cmap(objects[int(found.group(1))][1])
    result: list[tuple[float, str]] = []
    for _, (_head, raw) in sorted(objects.items()):
        if b"BT" not in raw or b" Tf" not in raw:
            continue
        stack: list[float] = []
        shift = 0.0
        text_x = 0.0
        mapping: dict[int, str] = {}
        for token in _LAYOUT.finditer(raw):
            if token.group("q"):
                stack.append(shift)
            elif token.group("Q"):
                shift = stack.pop() if stack else 0.0
            elif token.group("cx"):
                shift += float(token.group("cx"))
            elif token.group("tx"):
                text_x = float(token.group("tx"))
            elif token.group("font"):
                mapping = fonts.get(token.group("font"), {})
            elif token.group("literal") is not None:
                codes = _literal(token.group("literal"))
                line = "".join(mapping.get(code, "�") for code in codes)
                result.append((round(shift + text_x, 1), line))
    return result
