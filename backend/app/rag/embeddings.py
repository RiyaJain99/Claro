"""
EMBEDDINGS - turn text into vectors that capture meaning.

MODEL: BAAI/bge-small-en-v1.5 through fastembed (ONNX runtime, CPU).
- 384-dimensional vectors, ~130 MB model, fast enough on a laptop CPU.
- Runs locally: email text is never sent to a third-party embedding API,
  which matters for something as private as an inbox.

RERANKER: Xenova/ms-marco-MiniLM-L-6-v2 (cross-encoder).
A bi-encoder (the embedding model) scores query and chunk separately, so it
is fast but coarse. A cross-encoder reads query + chunk together and scores
relevance much more precisely, but is too slow to run on every chunk.
Standard pattern: retrieve ~20 candidates cheaply, then rerank only those.

FALLBACK: if the model cannot be downloaded (offline machine, blocked
network), a simple hashing embedder keeps the app working. It only matches
shared words, so search quality drops, and /rag/status reports which
embedder is active so evaluation numbers are never mixed up.
"""

import hashlib
import os
import re
import threading
from pathlib import Path
from typing import List, Optional

import numpy as np

DEFAULT_MODEL = os.environ.get("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
DEFAULT_RERANKER = os.environ.get("RERANKER_MODEL", "Xenova/ms-marco-MiniLM-L-6-v2")
CACHE_DIR = os.environ.get(
    "MODEL_CACHE_DIR", str(Path(__file__).resolve().parent.parent.parent / ".model_cache")
)

_lock = threading.Lock()
_embedder = None
_reranker = None
_reranker_loaded = False


def _normalize(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=-1, keepdims=True)
    norms[norms == 0] = 1.0
    return (m / norms).astype(np.float32)


class FastEmbedEmbedder:
    def __init__(self, model_name: str):
        from fastembed import TextEmbedding

        self.model = TextEmbedding(model_name=model_name, cache_dir=CACHE_DIR)
        self.name = f"fastembed:{model_name}"

    def embed_documents(self, texts: List[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 1), dtype=np.float32)
        return _normalize(np.array(list(self.model.passage_embed(texts)), dtype=np.float32))

    def embed_query(self, text: str) -> np.ndarray:
        return _normalize(np.array(list(self.model.query_embed(text)), dtype=np.float32))[0]


_TOKEN_RE = re.compile(r"[a-z0-9]+")


class HashingEmbedder:
    """Offline fallback: words and word pairs hashed into a fixed-size vector."""

    dim = 1024
    name = "hashing-fallback"

    def _vector(self, text: str) -> np.ndarray:
        tokens = _TOKEN_RE.findall(text.lower())
        features = tokens + [f"{a}_{b}" for a, b in zip(tokens, tokens[1:])]
        vec = np.zeros(self.dim, dtype=np.float32)
        for feat in features:
            h = int.from_bytes(hashlib.blake2b(feat.encode(), digest_size=8).digest(), "little")
            vec[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
        return np.sign(vec) * np.log1p(np.abs(vec))

    def embed_documents(self, texts: List[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        return _normalize(np.stack([self._vector(t) for t in texts]))

    def embed_query(self, text: str) -> np.ndarray:
        return _normalize(self._vector(text)[None, :])[0]


def get_embedder():
    """Return the shared embedder, loading the model on first use."""
    global _embedder
    with _lock:
        if _embedder is None:
            if os.environ.get("EMBEDDING_BACKEND", "fastembed").lower() == "hashing":
                _embedder = HashingEmbedder()
            else:
                try:
                    _embedder = FastEmbedEmbedder(DEFAULT_MODEL)
                    print(f"[RAG] Embedding model loaded: {DEFAULT_MODEL}")
                except Exception as e:
                    print(f"[RAG] Could not load {DEFAULT_MODEL} ({e}). Using the hashing fallback.")
                    _embedder = HashingEmbedder()
        return _embedder


class CrossEncoderReranker:
    def __init__(self, model_name: str):
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self.model = TextCrossEncoder(model_name=model_name, cache_dir=CACHE_DIR)
        self.name = model_name

    def scores(self, query: str, documents: List[str]) -> List[float]:
        return [float(s) for s in self.model.rerank(query, documents)]


def get_reranker() -> Optional[CrossEncoderReranker]:
    """Return the shared cross-encoder, or None if disabled or unavailable."""
    global _reranker, _reranker_loaded
    with _lock:
        if not _reranker_loaded:
            _reranker_loaded = True
            disabled = DEFAULT_RERANKER.lower() in ("", "none", "off")
            if not disabled and os.environ.get("EMBEDDING_BACKEND", "fastembed").lower() != "hashing":
                try:
                    _reranker = CrossEncoderReranker(DEFAULT_RERANKER)
                    print(f"[RAG] Reranker loaded: {DEFAULT_RERANKER}")
                except Exception as e:
                    print(f"[RAG] Reranker unavailable ({e}). Using fused ranking only.")
                    _reranker = None
        return _reranker


def warm_models() -> None:
    """Download and load both models (used when building the Docker image)."""
    get_embedder()
    get_reranker()


if __name__ == "__main__":
    warm_models()
