"""Layer 3: Document Processing. PDF -> clean text -> overlapping chunks."""
import os
import re
import uuid

from . import config


def clean(text: str) -> str:
    text = text.replace("\u00ad", "")
    text = re.sub(r"-\n(\w)", r"\1", text)      # re-join hyphenated line breaks
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def sanitize_filename(name: str | None) -> str:
    """Strip directory components so filenames are safe across OSes."""
    base = os.path.basename((name or "paper.pdf").replace("\\", "/")).strip()
    return base or "paper.pdf"


def is_pdf_bytes(header: bytes) -> bool:
    """Check standard PDF magic header."""
    return header.startswith(b"%PDF-")


def extract_text(pdf_path: str) -> str:
    import fitz  # PyMuPDF
    with fitz.open(pdf_path) as doc:
        pages = [page.get_text("text") for page in doc]
    text = clean("\n\n".join(pages))
    if len(text) < 200:
        raise ValueError("No readable text found (scanned PDF?). OCR is not enabled.")
    return text


def chunk_text(text: str, size: int = config.CHUNK_WORDS, overlap: int = config.CHUNK_OVERLAP):
    words = text.split()
    step = max(1, size - overlap)
    return [" ".join(words[i:i + size]) for i in range(0, len(words), step) if words[i:i + size]]


def paper_from_text(name: str, text: str) -> dict:
    text = clean(text)
    return {"id": uuid.uuid4().hex[:8], "name": sanitize_filename(name), "text": text, "chunks": chunk_text(text)}


def paper_from_pdf(pdf_path: str, name: str | None = None) -> dict:
    return paper_from_text(name or os.path.basename(pdf_path), extract_text(pdf_path))
