"""PDF loading with layout-aware line reconstruction.

Sustainability reports keep most KPIs in tables. Plain text extraction often emits one
table cell per line, which breaks the link between a row label ("Scope 1 emissions") and
its numbers. We rebuild *visual* lines by clustering words that share a baseline, so a
table row comes back as a single line: "Scope 1 (tCO2e) 12,345 11,980 10,876".
"""

from __future__ import annotations

import io
import re
import unicodedata
from pathlib import Path

from .lang import detect_language
from .models import Document, Page


def _visual_lines(words: list[tuple], y_tol: float = 3.0) -> tuple[list[str], list[list[tuple]]]:
    """Group PyMuPDF words (x0, y0, x1, y1, text, block, line, wno) into visual lines.

    Returns the line strings (cells separated by " | ") and, per line, the word boxes
    (x0, x1, text) used later for column alignment.
    """
    if not words:
        return [], []
    items = sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    lines: list[list[tuple]] = []
    cur: list[tuple] = []
    cur_y = None
    for w in items:
        yc = (w[1] + w[3]) / 2
        h = max(w[3] - w[1], 1.0)
        tol = max(y_tol, 0.45 * h)
        if cur_y is None or abs(yc - cur_y) <= tol:
            cur.append(w)
            cur_y = yc if cur_y is None else (cur_y * (len(cur) - 1) + yc) / len(cur)
        else:
            lines.append(cur)
            cur, cur_y = [w], yc
    if cur:
        lines.append(cur)
    out, boxes = [], []
    for ln in lines:
        ln.sort(key=lambda w: w[0])
        parts = [ln[0][4]]
        for prev, w in zip(ln, ln[1:], strict=False):
            gap = w[0] - prev[2]
            # a wide horizontal gap usually means a new table column
            parts.append(" | " if gap > 18 else " ")
            parts.append(w[4])
        text = re.sub(r"\s+", " ", "".join(parts)).strip()
        if text:
            out.append(text)
            boxes.append([(round(w[0], 1), round(w[2], 1), w[4]) for w in ln])
    return out, boxes


def load_pdf(
    source: str | Path | bytes, name: str | None = None, max_pages: int | None = None
) -> Document:
    import pymupdf

    if isinstance(source, (bytes, bytearray)):
        doc = pymupdf.open(stream=io.BytesIO(source), filetype="pdf")
        name = name or "uploaded.pdf"
    else:
        path = Path(source)
        doc = pymupdf.open(path)
        name = name or path.name
    pages = []
    try:
        for i, page in enumerate(doc):
            if max_pages is not None and i >= max_pages:
                break
            # NFKC folds ligatures (ﬁ, ﬂ) and full-width digits that break keyword matching
            words = [
                (*w[:4], unicodedata.normalize("NFKC", w[4]), *w[5:])
                for w in page.get_text("words")
            ]
            lines, boxes = _visual_lines(words)
            # Prose keeps PyMuPDF's block reading order (handles multi-column layouts);
            # tables use the visual lines, which keep a row's cells together.
            native = unicodedata.normalize("NFKC", page.get_text("text", sort=False))
            native = re.sub(r"-\n(?=[a-zçğıöşü])", "", native)  # de-hyphenate line breaks
            pages.append(Page(number=i + 1, text=native.strip(), lines=lines, boxes=boxes))
    finally:
        doc.close()
    lang = detect_language(" ".join(p.text for p in pages[:40]))
    return Document(name=name, language=lang, pages=pages)


def document_from_text(text: str, name: str = "text", language: str | None = None) -> Document:
    """Build a Document from plain text; form feeds (\\f) separate pages."""
    chunks = text.split("\f")
    pages = []
    for i, chunk in enumerate(chunks):
        lines = [ln.strip() for ln in chunk.splitlines() if ln.strip()]
        pages.append(Page(number=i + 1, text="\n".join(lines), lines=lines))
    return Document(name=name, language=language or detect_language(text), pages=pages)
