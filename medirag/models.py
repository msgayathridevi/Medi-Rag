"""Local models, loaded once on first use."""
from functools import lru_cache

from medirag import config

# BGE models expect this prefix on queries (not on documents).
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


@lru_cache(maxsize=1)
def _embedder():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(config.EMBED_MODEL)


@lru_cache(maxsize=1)
def _reranker():
    import torch
    from sentence_transformers import CrossEncoder
    return CrossEncoder(config.RERANK_MODEL, activation_fn=torch.nn.Identity())  # raw logits


@lru_cache(maxsize=1)
def _nli():
    from sentence_transformers import CrossEncoder
    return CrossEncoder(config.NLI_MODEL)


def embed(texts: list[str]):
    return _embedder().encode(texts, normalize_embeddings=True)


def embed_query(query: str):
    return embed([QUERY_PREFIX + query])[0]


def rerank(query: str, texts: list[str]) -> list[float]:
    return [float(s) for s in _reranker().predict([(query, t) for t in texts])]


def entailment(pairs: list[tuple[str, str]]) -> list[float]:
    """P(premise entails hypothesis) for each (premise, hypothesis) pair."""
    model = _nli()
    labels = {name.lower(): i for i, name in model.config.id2label.items()}
    probs = model.predict(pairs, apply_softmax=True)
    return [float(p[labels["entailment"]]) for p in probs]


def warm_up():
    embed_query("warm up")
    rerank("warm up", ["warm up"])
    entailment([("warm up", "warm up")])
