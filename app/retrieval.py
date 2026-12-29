"""Hybrid search over the help documents: BM25 (keywords) + TF-IDF cosine (vectors).

Written without a vector database on purpose: the corpus is tiny and every score
can be explained. Swap `search` for an embedding store when the corpus grows.
"""
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .semantic import cosine as dense_cosine

DOCS = Path(__file__).resolve().parent.parent / "data" / "docs"
STOP = set("a an and any are at be been but by can cannot could do does for from get got has have how i if in is it its me my "
           "not of on or our please so than that the their there they this to us was we what when where which who "
           "why will with would you your much many long take".split())


def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
            for w in words if w not in STOP]


@dataclass(frozen=True)
class Chunk:
    source: str
    heading: str
    text: str


def load_chunks(folder: Path = DOCS) -> list[Chunk]:
    chunks = []
    for path in sorted(folder.glob("*.md")):
        for block in re.split(r"(?m)^## ", path.read_text(encoding="utf-8"))[1:]:
            heading, _, body = block.partition("\n")
            chunks.append(Chunk(path.name, heading.strip(), body.strip()))
    return chunks


class Index:
    def __init__(self, chunks: list[Chunk], embed=None):
        self.chunks = chunks
        self.embed = embed
        self.dense = embed([f"{c.heading}. {c.text}" for c in chunks]) if embed else None
        self.tf = [Counter(tokens(f"{c.heading} {c.heading} {c.text}")) for c in chunks]
        self.avg_len = sum(sum(t.values()) for t in self.tf) / len(self.tf)
        df = Counter(w for t in self.tf for w in t)
        n = len(chunks)
        self.idf = {w: math.log(1 + (n - d + 0.5) / (d + 0.5)) for w, d in df.items()}
        self.vectors = [self._vector(t) for t in self.tf]

    def _vector(self, tf: Counter) -> dict[str, float]:
        vec = {w: c * self.idf.get(w, 0.0) for w, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {w: v / norm for w, v in vec.items()}

    def _bm25(self, query: list[str], i: int, k1: float = 1.5, b: float = 0.75) -> float:
        tf = self.tf[i]
        length = k1 * (1 - b + b * sum(tf.values()) / self.avg_len)
        return sum(self.idf.get(w, 0) * tf[w] * (k1 + 1) / (tf[w] + length) for w in query if w in tf)

    def search(self, question: str, k: int = 3, mode: str = "hybrid") -> list[tuple[Chunk, float]]:
        """Return up to k chunks.

        mode "keyword": reciprocal rank fusion of BM25 and TF-IDF cosine.
        mode "semantic": embedding similarity only (needs an embedding model).
        mode "hybrid": fusion of all three; falls back to keyword without embeddings.
        """
        if mode == "semantic":
            if not self.dense:
                raise ValueError("semantic mode needs an embedding model")
            scores = self.similarity(question)
            order = sorted(range(len(self.chunks)), key=lambda i: -scores[i])[:k]
            return [(self.chunks[i], scores[i]) for i in order]
        query = tokens(question)
        q_vec = self._vector(Counter(query))
        bm25 = [self._bm25(query, i) for i in range(len(self.chunks))]
        cosine = [sum(v * vec.get(w, 0) for w, v in q_vec.items()) for vec in self.vectors]
        rankings = [bm25, cosine]
        if self.dense and mode != "keyword":
            rankings.append(self.similarity(question))
        fused = Counter()
        for scores in rankings:
            ranked = sorted((i for i, s in enumerate(scores) if s > 0), key=lambda i: -scores[i])
            for rank, i in enumerate(ranked):
                fused[i] += 1 / (60 + rank)
        return [(self.chunks[i], s) for i, s in fused.most_common(k)]

    def similarity(self, question: str) -> list[float]:
        """Meaning-based score per chunk. All zeros when no embedding model is loaded."""
        if not self.embed:
            return [0.0] * len(self.chunks)
        vector = self.embed([question])[0]
        return [dense_cosine(vector, d) for d in self.dense]

    def coverage(self, question: str, chunk: Chunk) -> float:
        """Share of the question's words found in the chunk. Low means "don't answer"."""
        query = set(tokens(question))
        if not query:
            return 0.0
        return len(query & set(tokens(f"{chunk.heading} {chunk.text}"))) / len(query)
