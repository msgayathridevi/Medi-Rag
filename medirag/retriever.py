"""Hybrid retrieval: vector + BM25, merged with reciprocal rank fusion, then reranked."""
import re
import threading

import sqlite_vec

from medirag import config, models, store

STOPWORDS = set("a an and are as at be can do does for from how i if in is it my of on or should "
                "the this to what when which who with you your".split())
_lock = threading.Lock()
_conn = None


def fts_query(query: str) -> str:
    words = [w for w in re.findall(r"\w+", query.lower()) if w not in STOPWORDS]
    return " OR ".join(f'"{w}"' for w in words)


def rrf(rankings: list[list[int]], k: int = 60) -> list[int]:
    scores = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank + 1)
    return sorted(scores, key=scores.get, reverse=True)


def cut_at_elbow(scores: list[float], lowest: int, highest: int) -> int:
    """How many results to keep, given scores sorted best first.

    Cuts at the biggest drop between neighbouring scores, within [lowest, highest].
    """
    highest = min(highest, len(scores))
    if highest <= lowest:
        return highest
    # max() keeps the first of equal drops; if the list may end here, the last drop is to nothing.
    cuts = [k for k in range(lowest, highest + 1) if k < len(scores)]
    return max(cuts, key=lambda k: scores[k - 1] - scores[k]) if cuts else highest


def _search(sql: str, value) -> list[int]:
    """Run one search (rows of id, score; higher is better) and keep the hits before its elbow."""
    rows = _conn.execute(sql, (value, config.CANDIDATE_POOL)).fetchall()
    keep = cut_at_elbow([score for _, score in rows], config.MIN_CANDIDATES, config.CANDIDATE_POOL)
    return [row_id for row_id, _ in rows[:keep]]


def retrieve(query: str) -> list[tuple[store.Chunk, float]]:
    global _conn
    vector = sqlite_vec.serialize_float32(models.embed_query(query))
    with _lock:
        _conn = _conn or store.connect()
        dense = _search("SELECT rowid, -distance FROM chunks_vec "
                        "WHERE embedding MATCH ? AND k = ? ORDER BY distance", vector)
        match = fts_query(query)
        sparse = _search("SELECT rowid, -bm25(chunks_fts) FROM chunks_fts "
                         "WHERE chunks_fts MATCH ? ORDER BY bm25(chunks_fts) LIMIT ?", match) if match else []
        ids = rrf([dense, sparse])
        chunks = [store.Chunk(*_conn.execute("SELECT * FROM chunks WHERE id = ?", (i,)).fetchone())
                  for i in ids]
    if not chunks:
        return []
    scores = models.rerank(query, [c.full_text for c in chunks])
    ranked = sorted(zip(chunks, scores), key=lambda x: x[1], reverse=True)
    return ranked[:cut_at_elbow([score for _, score in ranked], config.MIN_TOP_K, config.MAX_TOP_K)]
