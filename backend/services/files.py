"""Accepting uploaded files safely, and reading the text in them."""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from uuid import uuid4

from docx import Document as WordDocument
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader

MAX_BYTES = 5 * 1024 * 1024
MAX_UNPACKED = 50 * 1024 * 1024  # a small Word file can hold an enormous one
MAX_PAGES, MAX_TEXT = 20, 60_000
TYPES = {".pdf": "application/pdf", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


class BadFile(Exception):
    """The file cannot be accepted. The message is for the person who chose it."""


def read_upload(name: str, data: bytes) -> tuple:
    """Check a file by what is in it, not by its name. Returns (extension, text)."""
    extension = Path(name).suffix.lower()
    if extension not in TYPES:
        raise BadFile("Choose a PDF or a Word .docx file")
    if not data:
        raise BadFile("This file is empty")
    if len(data) > MAX_BYTES:
        raise BadFile("This file is larger than 5 MB")
    text = _pdf_text(data) if extension == ".pdf" else _word_text(data)
    text = re.sub(r"[ \t\u00a0]+", " ", clean(text))
    return extension, re.sub(r"\s*\n\s*", "\n", text).strip()[:MAX_TEXT]


def clean(text: str) -> str:
    """Remove control characters, which Word files cannot hold and PDF files sometimes contain."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffe\uffff\ud800-\udfff]", "", text)


def store(folder: Path, extension: str, data: bytes) -> str:
    """Save under a name we chose, because an uploaded name could point somewhere else."""
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid4().hex}{extension}"
    (folder / name).write_bytes(data)
    return name


def _pdf_text(data: bytes) -> str:
    if not data.startswith(b"%PDF-"):
        raise BadFile("This is not a real PDF file")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise BadFile("This PDF has a password. Save a copy without one and try again")
        if len(reader.pages) > MAX_PAGES:
            raise BadFile(f"This PDF has more than {MAX_PAGES} pages")
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except BadFile:
        raise
    except Exception:  # a damaged file can fail in many ways inside the library
        raise BadFile("This PDF is damaged or uses a format that cannot be read") from None


def _word_text(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_UNPACKED:
                raise BadFile("This Word file is too large when unpacked")
            if "word/document.xml" not in archive.namelist():
                raise BadFile("This is not a real Word file")
        document = WordDocument(io.BytesIO(data))
        return "\n".join(_word_lines(document.iter_inner_content()))
    except BadFile:
        raise
    except Exception:
        raise BadFile("This Word file is damaged or cannot be read") from None


def _word_lines(blocks) -> list:
    lines = []
    for block in blocks:
        if isinstance(block, Paragraph):
            listed = "list" in (block.style.name or "").lower() if block.style else False
            numbered = block._p.pPr is not None and block._p.pPr.numPr is not None
            lines += [f"\u2022 {line}" if (listed or numbered) and line.strip() else line for line in block.text.split("\n")]
        elif isinstance(block, Table):  # many CV templates are one big table
            seen = set()
            for row in block.rows:
                for cell in row.cells:
                    if cell._tc not in seen:  # a merged cell is listed once for every column it covers
                        seen.add(cell._tc)
                        lines += _word_lines(cell.iter_inner_content())
    return lines
