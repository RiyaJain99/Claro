"""
HYBRID RETRIEVER - find the chunks most likely to answer a question.

1. Vector search: cosine similarity between the question vector and every
   chunk vector (a matrix multiply; fine for tens of thousands of chunks).
2. Keyword search: BM25 over the same chunks.
3. Reciprocal Rank Fusion (RRF): score = sum over lists of 1 / (60 + rank).
   RRF only uses ranks, so it merges two scores on different scales
   (cosine 0..1, BM25 0..inf) without any tuning.
4. Rerank the top candidates with a cross-encoder, if one is loaded.

INTERVIEW: "Why not just use a vector database?"
At inbox scale (thousands of chunks) brute-force numpy search takes a few
milliseconds. A vector DB (FAISS, Qdrant, pgvector) adds approximate
nearest-neighbour indexes that pay off at millions of vectors.
"""

import threading
from collections import OrderedDict
from dataclasses import dataclass
from typing import List, Optional

import numpy as np
from sqlalchemy.orm import Session

from app.database import RagChunk, q, uid
from app.rag.bm25 import BM25
from app.rag.embeddings import get_embedder, get_reranker
from app.rag.index import ensure_current_model, index_missing, index_version

RRF_K = 60
CANDIDATES_PER_LIST = 30
RERANK_POOL = 20


@dataclass
class Hit:
    chunk_id: str
    email_id: str
    source_type: str
    attachment_name: str
    page: int
    text: str
    score: float
    bm25: float
    cosine: float


@dataclass(frozen=True)
class _Row:
    # Plain copy of a RagChunk row. The cache outlives the request's DB
    # session, so it must not hold ORM objects (they detach and expire).
    id: str
    email_id: str
    source_type: str
    attachment_name: str
    page: int
    text: str


class _IndexCache:
    def __init__(self):
        self.version = -1
        self.model = ""
        self.rows: List[_Row] = []
        self.matrix: Optional[np.ndarray] = None
        self.bm25: Optional[BM25] = None


# One in-memory index per user, least recently used dropped past MAX_CACHED_USERS.
MAX_CACHED_USERS = 50
_caches: "OrderedDict[int, _IndexCache]" = OrderedDict()
_cache_lock = threading.Lock()


def _load(db: Session) -> _IndexCache:
    with _cache_lock:
        user_id = uid(db)
        index_missing(db)
        ensure_current_model(db)
        name = get_embedder().name
        _cache = _caches.get(user_id)
        if _cache is None:
            _cache = _caches[user_id] = _IndexCache()
            while len(_caches) > MAX_CACHED_USERS:
                _caches.popitem(last=False)
        _caches.move_to_end(user_id)
        if _cache.version == index_version(db) and _cache.model == name and _cache.rows:
            return _cache
        records = q(db, RagChunk).filter(RagChunk.embedding_model == name).all()
        rows = [
            _Row(r.id, r.email_id, r.source_type, r.attachment_name or "", r.page or 0, r.text)
            for r in records
        ]
        _cache.rows = rows
        _cache.matrix = (
            np.stack([np.frombuffer(r.embedding, dtype=np.float32) for r in records]) if records else None
        )
        _cache.bm25 = BM25([r.text for r in rows]) if rows else None
        _cache.version = index_version(db)
        _cache.model = name
        return _cache


def search(
    db: Session,
    query: str,
    top_k: int = 6,
    email_id: Optional[str] = None,
    exclude_email_id: Optional[str] = None,
    source_types: Optional[List[str]] = None,
) -> List[Hit]:
    """Return the top_k chunks for `query`, best first."""
    cache = _load(db)
    if not cache.rows:
        return []

    allowed = np.ones(len(cache.rows), dtype=bool)
    for i, r in enumerate(cache.rows):
        if email_id and r.email_id != email_id:
            allowed[i] = False
        if exclude_email_id and r.email_id == exclude_email_id:
            allowed[i] = False
        if source_types and r.source_type not in source_types:
            allowed[i] = False
    if not allowed.any():
        return []

    cosine = cache.matrix @ get_embedder().embed_query(query)
    bm25 = np.array(cache.bm25.scores(query), dtype=np.float32)
    cosine = np.where(allowed, cosine, -np.inf)
    bm25_masked = np.where(allowed, bm25, -np.inf)

    vec_rank = [int(i) for i in np.argsort(-cosine)[:CANDIDATES_PER_LIST] if np.isfinite(cosine[i])]
    kw_rank = [int(i) for i in np.argsort(-bm25_masked)[:CANDIDATES_PER_LIST] if bm25_masked[i] > 0]

    fused = {}
    for ranked in (vec_rank, kw_rank):
        for rank, idx in enumerate(ranked):
            fused[idx] = fused.get(idx, 0.0) + 1.0 / (RRF_K + rank + 1)
    pool = sorted(fused, key=lambda i: -fused[i])[:RERANK_POOL]

    reranker = get_reranker()
    if reranker and pool:
        rerank_scores = reranker.scores(query, [cache.rows[i].text for i in pool])
        order = sorted(zip(pool, rerank_scores), key=lambda x: -x[1])
        ranked = [(i, s) for i, s in order]
    else:
        ranked = [(i, fused[i]) for i in pool]

    hits = []
    for idx, score in ranked[:top_k]:
        r = cache.rows[idx]
        hits.append(Hit(
            chunk_id=r.id, email_id=r.email_id, source_type=r.source_type,
            attachment_name=r.attachment_name, page=r.page, text=r.text,
            score=float(score), bm25=float(bm25[idx]), cosine=float(cosine[idx]),
        ))
    return hits


def rank_emails(hits: List[Hit]) -> List[str]:
    """Distinct email ids in the order they first appear in the hit list."""
    seen, ordered = set(), []
    for h in hits:
        if h.email_id not in seen:
            seen.add(h.email_id)
            ordered.append(h.email_id)
    return ordered
