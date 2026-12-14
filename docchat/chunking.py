"""Split sections into overlapping chunks. Chunks never cross a page, so every citation names one page."""
from __future__ import annotations

from .config import CHUNK_WORDS, OVERLAP_WORDS


def chunk_text(text: str, size: int = CHUNK_WORDS, overlap: int = OVERLAP_WORDS) -> list[str]:
    if overlap >= size:
        raise ValueError("overlap must be smaller than size")
    words = text.split()
    if not words:
        return []
    step, out = size - overlap, []
    for start in range(0, len(words), step):
        out.append(" ".join(words[start:start + size]))
        if start + size >= len(words):
            break
    return out


def chunk_sections(sections: list[dict], size: int = CHUNK_WORDS, overlap: int = OVERLAP_WORDS) -> list[dict]:
    return [{"page": s["page"], "idx": j, "text": piece}
            for s in sections for j, piece in enumerate(chunk_text(s["text"], size, overlap))]
