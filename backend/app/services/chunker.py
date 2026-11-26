# app/services/chunker.py
"""Fragmentación de texto por página, respetando oraciones y con solapamiento.

Los fragmentos nunca cruzan páginas, así cada uno conserva su número de página exacto.
"""
import re
from dataclasses import dataclass

MIN_CHUNK_CHARS = 25  # descarta restos como números de página o encabezados sueltos

_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")
_HYPHEN_BREAK = re.compile(r"(\w)-\n(\w)")
_WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class Chunk:
    page: int
    text: str


def _normalize(text: str) -> str:
    text = _HYPHEN_BREAK.sub(r"\1\2", text)  # "ecosis-\ntema" -> "ecosistema"
    return _WHITESPACE.sub(" ", text).strip()


def _pieces(text: str, size: int):
    """Oraciones; las que superan `size` se parten por palabras."""
    for sentence in _SENTENCE_END.split(text):
        if len(sentence) <= size:
            yield sentence
            continue
        buf = ""
        for word in sentence.split(" "):
            if buf and len(buf) + 1 + len(word) > size:
                yield buf
                buf = word
            else:
                buf = f"{buf} {word}" if buf else word
        if buf:
            yield buf


def _tail(text: str, overlap: int) -> str:
    """Últimos `overlap` caracteres, empezando en un límite de palabra."""
    if overlap <= 0:
        return ""
    tail = text[-overlap:]
    space = tail.find(" ")
    return tail[space + 1:] if space != -1 and len(text) > overlap else tail


def chunk_pages(pages: list[tuple[int, str]], size: int, overlap: int) -> list[Chunk]:
    result: list[Chunk] = []
    for page_no, raw in pages:
        text = _normalize(raw)
        if not text:
            continue

        current = ""
        for piece in _pieces(text, size):
            if current and len(current) + 1 + len(piece) > size:
                result.append(Chunk(page_no, current))
                tail = _tail(current, overlap)
                current = f"{tail} {piece}" if tail and len(tail) + 1 + len(piece) <= size else piece
            else:
                current = f"{current} {piece}" if current else piece
        if current:
            result.append(Chunk(page_no, current))

    return [c for c in result if len(c.text) >= MIN_CHUNK_CHARS]
