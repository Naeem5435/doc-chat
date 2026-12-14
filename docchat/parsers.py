"""Turn uploaded files into text sections. PDFs keep their page numbers; other files are split into parts."""
from __future__ import annotations

import io
import re
from pathlib import Path

SUPPORTED = {".pdf": "PDF", ".docx": "Word", ".txt": "Text", ".md": "Markdown"}
PART_WORDS = 400


def clean(text: str) -> str:
    text = text.replace("­", "")
    text = re.sub(r"-\n(\w)", r"\1", text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def _parts(text: str) -> list[dict]:
    words = text.split()
    return [{"page": i // PART_WORDS + 1, "text": " ".join(words[i:i + PART_WORDS])}
            for i in range(0, len(words), PART_WORDS)]


def read_document(filename: str, data: bytes) -> tuple[str, list[dict]]:
    """Return (unit, sections). unit is 'page' for PDFs and 'part' otherwise; sections are [{page, text}]."""
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED:
        raise ValueError(f"{filename}: unsupported file type. Use {', '.join(SUPPORTED)}")
    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        pages = []
        for i, page in enumerate(reader.pages):
            text = clean(page.extract_text() or "")
            if text:
                pages.append({"page": i + 1, "text": text})
        return "page", pages
    if ext == ".docx":
        from docx import Document
        doc = Document(io.BytesIO(data))
        text = "\n\n".join(p.text for p in doc.paragraphs if p.text.strip())
        return "part", _parts(clean(text))
    return "part", _parts(clean(data.decode("utf-8", errors="replace")))
