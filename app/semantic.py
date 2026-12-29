"""Optional meaning-based search. Needs `pip install -r requirements-semantic.txt`.

Two small local models, no API key:
- an embedding model finds the passage closest in meaning to the question;
- a cross-encoder (reranker) reads question and passage together and scores
  whether the passage actually answers it. Embeddings alone think "Do you ship
  to Germany?" is about shipping charges; the reranker does not.
"""
import os

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
RERANK_MODEL = os.getenv("RERANK_MODEL", "BAAI/bge-reranker-v2-m3-int8")


def enabled() -> bool:
    return os.getenv("SEMANTIC_SEARCH") == "1" or os.getenv("RETRIEVAL_MODE", "keyword") != "keyword"


_CACHE: dict = {}
_MEMOS: list[dict] = []


def clear_memos() -> None:
    """Forget cached vectors and scores (keeps the models). Used so latency is measured cold."""
    for memo in _MEMOS:
        memo.clear()


def load_embedder(force: bool = False):
    """Return a cached function(texts) -> unit vectors, or None when not switched on."""
    if not (force or enabled()):
        return None
    if "embed" not in _CACHE:
        from fastembed import TextEmbedding

        model = TextEmbedding(EMBED_MODEL)
        memo: dict[str, list[float]] = {}
        _MEMOS.append(memo)

        def embed(texts):
            todo = [t for t in texts if t not in memo]
            for t, v in zip(todo, model.embed(todo)):
                memo[t] = v.tolist()
            return [memo[t] for t in texts]
        _CACHE["embed"] = embed
    return _CACHE["embed"]


def load_reranker(force: bool = False):
    """Return a function(question, passage) -> relevance logit, or None when not switched on."""
    if not (force or enabled()):
        return None
    if "rerank" not in _CACHE:
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        model = TextCrossEncoder(RERANK_MODEL)
        memo: dict[tuple[str, str], float] = {}
        _MEMOS.append(memo)

        def rerank(question, passage):
            if (question, passage) not in memo:
                memo[question, passage] = float(next(iter(model.rerank(question, [passage]))))
            return memo[question, passage]
        _CACHE["rerank"] = rerank
    return _CACHE["rerank"]


def cosine(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))
