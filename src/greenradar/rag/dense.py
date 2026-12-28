"""Optional retriever: Radar's lexical ranking fused with dense search in an HNSW index.

The index is minihnsw (https://github.com/onur-ortac/hnsw-from-scratch); the embeddings come
from a small multilingual sentence model. Install with ``pip install -e ".[hnsw]"`` and select
with ``--retriever hnsw`` or ``GREENRADAR_RETRIEVER=hnsw``. Nothing here is imported otherwise.
"""

from __future__ import annotations

from functools import lru_cache

from ..models import Document
from .retriever import Chunk, HybridRetriever, chunk_document

MODEL = "intfloat/multilingual-e5-small"
INSTALL_HINT = 'the hnsw retriever needs extra packages: pip install -e ".[hnsw]"'


@lru_cache(maxsize=1)
def _e5():
    """(passage embedder, query embedder); E5 models are trained with these prefixes."""
    try:
        from minihnsw.rag import SentenceTransformerEmbedder

        emb = SentenceTransformerEmbedder(MODEL)
    except ImportError as e:
        raise RuntimeError(INSTALL_HINT) from e
    return emb.with_prefix("passage: "), emb.with_prefix("query: ")


class HNSWHybridRetriever:
    """Same interface as ``HybridRetriever``. ``embedders`` is a (passages, queries) pair of
    callables ``list[str] -> array``; the default downloads the E5 model on first use."""

    def __init__(self, chunks: list[Chunk], embedders=None):
        try:
            from minihnsw.rag import DenseStore
        except ImportError as e:
            raise RuntimeError(INSTALL_HINT) from e

        self.chunks = chunks
        self.lexical = HybridRetriever(chunks) if chunks else None
        self.dense = DenseStore(*(embedders or _e5()))
        self.dense.add([c.text for c in chunks])

    @classmethod
    def from_document(cls, doc: Document, embedders=None) -> HNSWHybridRetriever:
        return cls(chunk_document(doc), embedders)

    def search(
        self, query: str, k: int = 5, rrf_k: int = 60, depth: int = 20
    ) -> list[tuple[Chunk, float]]:
        """Fuse the top ``depth`` of both rankings with RRF and return the best ``k``."""
        from minihnsw.rag import rrf

        if not self.chunks:
            return []
        depth = max(depth, k)
        pos = {c.id: i for i, c in enumerate(self.chunks)}
        lex = [pos[c.id] for c, _ in self.lexical.search(query, k=depth)]
        den = [h.id for h in self.dense.search(query, k=depth, ef=max(64, depth))]
        return [(self.chunks[i], s) for i, s in rrf([lex, den], k=rrf_k)[:k]]
