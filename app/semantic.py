"""Optional meaning-based search. Needs `pip install -r requirements-semantic.txt`.

Two small local models, no API key:
- an embedding model finds the passage closest in meaning to the question;
- a cross-encoder (reranker) reads question and passage together and scores
  whether the passage actually answers it. Embeddings alone think "Do you ship
  to Germany?" is about shipping charges; the reranker does not.
"""
import os

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"


def enabled() -> bool:
    return os.getenv("SEMANTIC_SEARCH") == "1"


def load_embedder():
    """Return a function(texts) -> unit vectors, or None when not switched on."""
    if not enabled():
        return None
    from fastembed import TextEmbedding

    model = TextEmbedding(EMBED_MODEL)
    return lambda texts: [v.tolist() for v in model.embed(list(texts))]


def load_reranker():
    """Return a function(question, passage) -> relevance score, or None when not switched on."""
    if not enabled():
        return None
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    model = TextCrossEncoder(RERANK_MODEL)
    return lambda question, passage: float(next(iter(model.rerank(question, [passage]))))


def cosine(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))
