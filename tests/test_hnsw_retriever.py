"""Optional HNSW retriever. The model is replaced by a hashing embedder, so nothing is downloaded."""

import sys

import pytest

from greenradar import rag
from greenradar.llm.extractor import answer_question, build_context
from greenradar.rag import HybridRetriever, get_retriever


def test_default_stays_lexical_without_the_extra(en_doc, monkeypatch):
    monkeypatch.delenv("GREENRADAR_RETRIEVER", raising=False)
    monkeypatch.setitem(sys.modules, "minihnsw", None)  # import would fail
    assert type(get_retriever(en_doc)) is HybridRetriever
    assert answer_question(en_doc, "net zero target")["sources"]


def test_missing_extra_and_unknown_name_say_what_to_do(en_doc, monkeypatch):
    monkeypatch.setattr(rag, "_HNSW_CACHE", type(rag._HNSW_CACHE)())
    monkeypatch.setitem(sys.modules, "minihnsw", None)
    monkeypatch.setitem(sys.modules, "minihnsw.rag", None)
    with pytest.raises(RuntimeError, match="hnsw"):
        get_retriever(en_doc, "hnsw")
    with pytest.raises(ValueError, match="lexical, hnsw"):
        get_retriever(en_doc, "typo")


@pytest.fixture
def fake_model(monkeypatch):
    mini = pytest.importorskip("minihnsw.rag")
    from greenradar.rag import dense

    calls = []

    def passages(texts):
        calls.append(len(texts))
        return mini.HashingEmbedder()(texts)

    monkeypatch.setattr(dense, "_e5", lambda: (passages, mini.HashingEmbedder()))
    monkeypatch.setattr(rag, "_HNSW_CACHE", type(rag._HNSW_CACHE)())
    return calls


def test_hnsw_retriever_finds_turkish_target_and_embeds_once(tr_doc, fake_model, monkeypatch):
    monkeypatch.setenv("GREENRADAR_RETRIEVER", "hnsw")
    out = answer_question(tr_doc, "net sıfır emisyon hedefi", k=1)
    assert "net sıfır" in out["sources"][0]["text"]
    answer_question(tr_doc, "toplam atık")
    assert "EXCERPTS" in build_context(tr_doc)
    assert len(fake_model) == 1


def test_fusion_adds_what_the_lexical_ranking_missed(fake_model):
    """A passage that shares no word or n-gram with the query can only come from dense search."""
    import numpy as np

    from greenradar.rag import Chunk
    from greenradar.rag.dense import HNSWHybridRetriever

    chunks = [Chunk(0, 1, "board members"), Chunk(1, 2, "xyzzy"), Chunk(2, 3, "waste water")]
    vecs = {"board members": [1, 0, 0], "xyzzy": [0, 1, 0], "waste water": [0, 0, 1]}
    emb = (
        lambda ts: np.array([vecs[t] for t in ts], np.float32),
        lambda qs: np.array([[0, 1, 0.1]] * len(qs), np.float32),
    )
    q = "waste"
    assert [c.id for c, _ in HybridRetriever(chunks).search(q)] == [2]
    ids = [c.id for c, _ in HNSWHybridRetriever(chunks, emb).search(q)]
    assert ids[0] == 2 and 1 in ids[:2]


def test_empty_report(fake_model):
    from greenradar.rag.dense import HNSWHybridRetriever

    assert HNSWHybridRetriever([]).search("anything") == []
