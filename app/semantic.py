"""Optional meaning-based search. Needs `pip install -r requirements-semantic.txt`."""
import os


def load_embedder():
    """Return a function(texts) -> unit vectors, or None when not switched on."""
    if os.getenv("SEMANTIC_SEARCH") != "1":
        return None
    from fastembed import TextEmbedding

    model = TextEmbedding("BAAI/bge-small-en-v1.5")
    return lambda texts: [v.tolist() for v in model.embed(list(texts))]


def cosine(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))
