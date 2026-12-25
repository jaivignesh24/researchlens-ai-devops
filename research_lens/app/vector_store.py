"""Layer 5: Data Storage. Embeddings + similarity search (FAISS if present, else numpy)."""
import hashlib
import logging
import re
from threading import Lock

import numpy as np

from . import config

logger = logging.getLogger("research_lens.vector_store")

_encoder = None
_encoder_failed = False
_encoder_lock = Lock()
_DIM = 512

try:
    import faiss  # type: ignore

    _FAISS_AVAILABLE = True
except ImportError:
    faiss = None
    _FAISS_AVAILABLE = False


def _stable_bucket(token: str) -> int:
    """Deterministic hash bucket across processes, containers, and restarts."""
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big") % _DIM


def _hash_embed(texts):
    """Offline fallback: deterministic hashed bag-of-words."""
    out = np.zeros((len(texts), _DIM), dtype="float32")
    for i, t in enumerate(texts):
        for w in re.findall(r"[a-z0-9]{3,}", t.lower()):
            out[i, _stable_bucket(w)] += 1.0
    norms = np.linalg.norm(out, axis=1, keepdims=True)
    return out / np.maximum(norms, 1e-9)


def active_embedding_backend() -> str:
    if config.EMBED_BACKEND == "hash" or _encoder_failed:
        return "hash"
    if _encoder is not None:
        return "sentence-transformers"
    return config.EMBED_BACKEND


def embed(texts):
    global _encoder, _encoder_failed
    texts = list(texts)
    if not texts:
        return np.zeros((0, _DIM), dtype="float32")
    if config.EMBED_BACKEND == "hash" or _encoder_failed:
        return _hash_embed(texts)
    try:
        with _encoder_lock:
            if _encoder is None and not _encoder_failed:
                from sentence_transformers import SentenceTransformer
                _encoder = SentenceTransformer(config.EMBED_MODEL)
        vecs = _encoder.encode(texts, normalize_embeddings=True)
        return np.asarray(vecs, dtype="float32")
    except Exception as exc:
        if not _encoder_failed:
            logger.warning(
                "Falling back to deterministic hash embeddings",
                extra={"embed_model": config.EMBED_MODEL, "error": str(exc)},
            )
            _encoder_failed = True
        return _hash_embed(texts)


def cosine(a, b) -> float:
    a, b = np.asarray(a), np.asarray(b)
    return float(a @ b / max(np.linalg.norm(a) * np.linalg.norm(b), 1e-9))


class VectorStore:
    """Stores every chunk with its paper id; supports per-paper filtered search."""

    def __init__(self):
        self.meta: list[dict] = []
        self.vecs = None
        self._index = None
        self.backend = "faiss" if _FAISS_AVAILABLE else "numpy"

    def add_paper(self, paper: dict):
        v = np.ascontiguousarray(embed(paper["chunks"]), dtype="float32")
        if v.size == 0:
            return
        self.meta += [
            {"paper_id": paper["id"], "paper": paper["name"], "chunk_id": i, "text": c}
            for i, c in enumerate(paper["chunks"])
        ]
        self.vecs = v if self.vecs is None else np.vstack([self.vecs, v])
        if _FAISS_AVAILABLE:
            if self._index is None:
                self._index = faiss.IndexFlatIP(v.shape[1])
            self._index.add(v)

    def search(self, query: str, k: int = 3, paper_id: str | None = None):
        if self.vecs is None or not self.meta or k <= 0:
            return []
        q = np.ascontiguousarray(embed([query]), dtype="float32")
        q_vec = q[0]

        if paper_id is None and self._index is not None:
            top_k = min(k, len(self.meta))
            scores, indices = self._index.search(q, top_k)
            return [
                {**self.meta[int(idx)], "score": float(sc)}
                for sc, idx in zip(scores[0], indices[0])
                if int(idx) >= 0
            ]

        if paper_id is not None:
            cand_idx = [i for i, m in enumerate(self.meta) if m["paper_id"] == paper_id]
            if not cand_idx:
                return []
            cand_scores = self.vecs[cand_idx] @ q_vec
            order = np.argsort(-cand_scores)[:k]
            return [{**self.meta[cand_idx[int(pos)]], "score": float(cand_scores[int(pos)])} for pos in order]

        scores = self.vecs @ q_vec
        order = np.argsort(-scores)[:k]
        return [{**self.meta[int(idx)], "score": float(scores[int(idx)])} for idx in order]

    def paper_vector(self, paper_id: str):
        idx = [i for i, m in enumerate(self.meta) if m["paper_id"] == paper_id]
        return self.vecs[idx].mean(axis=0)
