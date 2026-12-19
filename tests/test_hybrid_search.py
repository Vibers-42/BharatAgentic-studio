"""Hybrid search: the question's words, reciprocal rank fusion, and the relevance rule (a keyword hit may be a
little below the similarity threshold, never far below it). Against a real Postgres for the full-text part."""

import dataclasses
import os

import numpy as np
import pytest

from app.rag import retrieve as R
from app.rag.store import Chunk

DB_URL = os.getenv("TEST_DATABASE_URL")
if DB_URL:
    os.environ["DATABASE_URL"] = DB_URL


def chunk(i, sim):
    return Chunk(i, "s", "f.pdf", i, 1, f"text {i}", sim)


def test_terms_keep_names_codes_and_numbers_but_drop_common_words():
    assert R.terms_of("What is the refund for ORD-1002 on an MRI? Rs 450") == ["refund", "ord", "1002", "mri", "rs", "450"]
    assert R.terms_of("lab test cancel chesthe refund enta vastundi?")[:3] == ["lab", "test", "cancel"]
    assert R.terms_of("ఎంఆర్ఐ ధర ఎంత?") == ["ఎంఆర్ఐ", "ధర", "ఎంత"]
    assert R.terms_of("x') | !(yy & z:*") == ["yy"]  # nothing that could change the full-text query survives
    assert len(R.terms_of(" ".join(f"word{i}" for i in range(40)))) == R.MAX_TERMS


def test_fusion_rewards_chunks_found_both_ways():
    a, b, c = chunk(1, 0.7), chunk(2, 0.6), chunk(3, 0.4)
    fused = R.fuse([a, b], [c, b])
    assert [x.id for x, _, _ in fused] == [2, 1, 3]  # b is in both lists
    assert {x.id: words for x, _, words in fused} == {1: False, 2: True, 3: True}


def test_a_keyword_hit_rescues_a_near_miss_only(monkeypatch):
    settings = dataclasses.replace(R.settings, min_similarity=0.5, top_k=4, hybrid_search=True)
    monkeypatch.setattr(R, "settings", settings)
    monkeypatch.setattr(R.embeddings, "embed_one", lambda q: [0.0])
    near, far, strong = chunk(1, 0.46), chunk(2, 0.30), chunk(3, 0.62)
    monkeypatch.setattr(R.store, "search", lambda v, ids, k, scope: [strong, near, far])
    monkeypatch.setattr(R.store, "keyword_search", lambda terms, v, ids, k, scope: [near, far])
    relevant, candidates = R.retrieve("MRI refund", ["s"])
    assert {c.id for c in relevant} == {1, 3} and {c.id for c in candidates} == {1, 2, 3}
    # Vector only: the near miss is dropped.
    relevant, _ = R.retrieve("MRI refund", ["s"], hybrid=False)
    assert [c.id for c in relevant] == [3]


def test_keyword_search_failure_falls_back_to_vector_search(monkeypatch):
    monkeypatch.setattr(R, "settings", dataclasses.replace(R.settings, min_similarity=0.5, hybrid_search=True))
    monkeypatch.setattr(R.embeddings, "embed_one", lambda q: [0.0])
    monkeypatch.setattr(R.store, "search", lambda v, ids, k, scope: [chunk(1, 0.8)])

    def broken(*a, **k):
        raise RuntimeError("index missing")
    monkeypatch.setattr(R.store, "keyword_search", broken)
    assert [c.id for c in R.retrieve("anything", ["s"])[0]] == [1]


def unit(seed):
    v = np.random.default_rng(seed).normal(size=1024)
    return list(v / np.linalg.norm(v))


@pytest.mark.skipif(not DB_URL, reason="set TEST_DATABASE_URL to a Postgres with pgvector")
def test_keyword_search_in_postgres_finds_exact_codes_within_the_connected_sources_only():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.rag import store
    with TestClient(app):
        try:
            store.replace_source("test_kw_a", "source_doc", "a.pdf",
                                 [(1, "Order ORD-1002 was refunded Rs 960."), (2, "Clinic opens at 8 am.")], [unit(1), unit(2)], "test")
            store.replace_source("test_kw_b", "source_doc", "b.pdf", [(1, "ORD-1002 belongs to another graph.")], [unit(3)], "test")
            found = store.keyword_search(R.terms_of("what happened to ORD-1002?"), unit(4), ["test_kw_a"], 5, "test")
            assert [c.content for c in found] == ["Order ORD-1002 was refunded Rs 960."]
            assert store.keyword_search(["nothingmatches"], unit(4), ["test_kw_a"], 5, "test") == []
            assert store.keyword_search(R.terms_of("ORD-1002"), unit(4), ["test_kw_a"], 5, "other-scope") == []
        finally:
            from app.db import get_conn
            with get_conn() as conn:
                conn.execute("DELETE FROM chunks WHERE source_id LIKE 'test_kw_%'")


def test_rerank_prefers_chunks_with_the_question_words_and_drops_near_copies():
    def c(i, sim, text, idx=None):
        return Chunk(i, "s", "f.pdf", i if idx is None else idx, 1, text, sim)
    a = c(1, 0.70, "General visiting hours for all wards are 4 pm to 7 pm.")
    b = c(2, 0.68, "An MRI scan costs Rs 6,500 and needs an appointment.")
    dup = c(3, 0.69, "An MRI scan costs Rs 6,500 and needs an appointment two days ahead.")
    out = R.rerank("How much does an MRI scan cost?", [(a, 0.03, False), (b, 0.03, True), (dup, 0.02, True)], k=3)
    assert [x.id for x, _, _ in out] == [3, 1]  # the best MRI chunk first; its near-copy (2) dropped
    assert len(out) == 2


def test_rerank_can_be_turned_off(monkeypatch):
    monkeypatch.setattr(R, "settings", dataclasses.replace(R.settings, min_similarity=0.5, top_k=2, hybrid_search=True, rerank=True))
    monkeypatch.setattr(R.embeddings, "embed_one", lambda q: [0.0])
    x, y = Chunk(1, "s", "f", 1, 1, "visiting hours", 0.8), Chunk(2, "s", "f", 2, 1, "mri cost rs 6500", 0.75)
    monkeypatch.setattr(R.store, "search", lambda v, ids, k, scope: [x, y])
    monkeypatch.setattr(R.store, "keyword_search", lambda terms, v, ids, k, scope: [])
    assert [c.id for c in R.retrieve("mri cost", ["s"])[1]] == [2, 1]
    assert [c.id for c in R.retrieve("mri cost", ["s"], rerank_on=False)[1]] == [1, 2]
