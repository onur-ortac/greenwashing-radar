import os
from collections import OrderedDict

from .retriever import Chunk, HybridRetriever, chunk_document

__all__ = ["RETRIEVERS", "Chunk", "HybridRetriever", "chunk_document", "get_retriever"]

RETRIEVERS = ("lexical", "hnsw")
_HNSW_CACHE: OrderedDict = OrderedDict()  # embedding a report is slow, so keep the last few


def get_retriever(doc, kind: str | None = None):
    """Retriever for one report. ``kind`` falls back to GREENRADAR_RETRIEVER, then "lexical"."""
    kind = (kind or os.getenv("GREENRADAR_RETRIEVER") or "lexical").lower()
    if kind not in RETRIEVERS:
        raise ValueError(f"unknown retriever {kind!r}, expected one of {', '.join(RETRIEVERS)}")
    if kind == "lexical":
        return HybridRetriever.from_document(doc)

    from .dense import HNSWHybridRetriever

    chunks = chunk_document(doc)
    key = tuple((c.page, c.text) for c in chunks)
    if key not in _HNSW_CACHE:
        _HNSW_CACHE[key] = HNSWHybridRetriever(chunks)
        if len(_HNSW_CACHE) > 4:
            _HNSW_CACHE.popitem(last=False)
    _HNSW_CACHE.move_to_end(key)
    return _HNSW_CACHE[key]
