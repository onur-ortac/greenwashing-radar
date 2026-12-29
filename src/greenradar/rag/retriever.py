"""Hybrid lexical retriever: BM25 over words + TF-IDF over character n-grams.

Why not a dense embedding model by default? Reports are long, numeric and bilingual;
character n-grams handle Turkish agglutination ("emisyonlarımızı" ~ "emisyon") without a
stemmer, BM25 rewards exact KPI terms ("Scope 1", "tCO2e"), and both run offline in
milliseconds with no model download, which keeps CI and the demo free. The two rankings
are fused with Reciprocal Rank Fusion (RRF).
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

import numpy as np

from ..models import Document

_TOKEN = re.compile(r"[a-zçğıöşü0-9]+", re.I)


def _tok(text: str) -> list[str]:
    text = text.replace("İ", "i").replace("I", "ı").lower()
    return _TOKEN.findall(text)


@dataclass
class Chunk:
    id: int
    page: int
    text: str


def chunk_document(doc: Document, max_chars: int = 1200, overlap_lines: int = 2) -> list[Chunk]:
    chunks: list[Chunk] = []
    for page in doc.pages:
        lines = page.text.splitlines() or page.lines
        buf: list[str] = []
        size = 0
        for ln in lines:
            if size + len(ln) > max_chars and buf:
                chunks.append(Chunk(len(chunks), page.number, "\n".join(buf)))
                buf = buf[-overlap_lines:] if overlap_lines else []
                size = sum(len(x) for x in buf)
            buf.append(ln)
            size += len(ln) + 1
        if buf:
            chunks.append(Chunk(len(chunks), page.number, "\n".join(buf)))
    return chunks


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tf = [Counter(d) for d in docs]
        self.len = np.array([len(d) for d in docs], dtype=float)
        self.avg = float(self.len.mean()) if len(docs) else 0.0
        df: Counter = Counter()
        for d in docs:
            df.update(set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query: list[str]) -> np.ndarray:
        out = np.zeros(len(self.tf))
        for i, tf in enumerate(self.tf):
            s = 0.0
            for q in query:
                f = tf.get(q)
                if f:
                    s += (
                        self.idf[q]
                        * f
                        * (self.k1 + 1)
                        / (f + self.k1 * (1 - self.b + self.b * self.len[i] / max(self.avg, 1)))
                    )
            out[i] = s
        return out


class HybridRetriever:
    def __init__(self, chunks: list[Chunk]):
        from sklearn.feature_extraction.text import TfidfVectorizer

        self.chunks = chunks
        self.bm25 = BM25([_tok(c.text) for c in chunks])
        self.vec = TfidfVectorizer(
            analyzer="char_wb", ngram_range=(3, 5), min_df=1, sublinear_tf=True, lowercase=True
        )
        # a scanned PDF has no text, and the vectorizer cannot be fitted on nothing
        self.mat = self.vec.fit_transform([c.text for c in chunks]) if chunks else None

    @classmethod
    def from_document(cls, doc: Document) -> HybridRetriever:
        return cls(chunk_document(doc))

    def search(self, query: str, k: int = 5, rrf_k: int = 60) -> list[tuple[Chunk, float]]:
        if not self.chunks:
            return []
        bm = self.bm25.scores(_tok(query))
        qv = self.vec.transform([query])
        cs = (self.mat @ qv.T).toarray().ravel()
        fused = np.zeros(len(self.chunks))
        for scores in (bm, cs):
            order = np.argsort(-scores)
            for rank, idx in enumerate(order):
                if scores[idx] > 0:
                    fused[idx] += 1.0 / (rrf_k + rank + 1)
        top = np.argsort(-fused)[:k]
        return [(self.chunks[i], float(fused[i])) for i in top if fused[i] > 0]
