"""Prometheus V9 — Vector embedding with sentence-transformers + numpy cosine search.

Uses all-MiniLM-L6-v2 (384-dim, already cached in ~/.cache/huggingface/hub/).
No hash-based pseudo-embeddings. Real semantic vectors.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

# Force HF mirror for China network
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")


class VectorEngine:
    """Sentence-transformers embedding + numpy cosine similarity search."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2", dimension: int = 384,
                 cache_size: int = 10000, cache_ttl: int = 300) -> None:
        self._model_name = model_name
        self._dimension = dimension
        self._cache_size = cache_size
        self._cache_ttl = cache_ttl
        self._model: Any = None
        self._lock = threading.Lock()
        # LRU cache: {text_hash: (embedding_array, timestamp)}
        self._cache: dict[str, tuple[np.ndarray, float]] = {}
        self._cache_order: list[str] = []

    # ── Model Loading ──────────────────────────────────────────────────────

    def _ensure_model(self) -> Any:
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model
            try:
                from sentence_transformers import SentenceTransformer
                self._model = SentenceTransformer(self._model_name)
                logger.info(f"Loaded embedding model: {self._model_name}")
            except ImportError:
                logger.error("sentence-transformers not installed. Run: pip install sentence-transformers")
                raise
            except Exception as e:
                logger.error(f"Failed to load model {self._model_name}: {e}")
                raise
        return self._model

    # ── Embedding ──────────────────────────────────────────────────────────

    def embed(self, text: str) -> list[float]:
        """Embed a single text string into a 384-dim vector."""
        if not text.strip():
            return [0.0] * self._dimension
        cache_key = self._cache_key(text)
        # Check cache
        if cache_key in self._cache:
            vec, ts = self._cache[cache_key]
            if time.time() - ts < self._cache_ttl:
                self._promote_cache(cache_key)
                return vec.tolist()
        # Compute
        model = self._ensure_model()
        vec_np = model.encode(text, normalize_embeddings=True)
        if isinstance(vec_np, np.ndarray):
            result = vec_np.astype(np.float32)
        else:
            result = np.array(vec_np, dtype=np.float32)
        # Normalize to unit vector
        norm = np.linalg.norm(result)
        if norm > 1e-8:
            result = result / norm
        # Store in cache
        self._put_cache(cache_key, result)
        return result.tolist()

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Embed multiple texts in a single batch for efficiency."""
        if not texts:
            return []
        model = self._ensure_model()
        # Separate empty texts
        results: list[list[float]] = []
        non_empty_indices: list[int] = []
        non_empty_texts: list[str] = []
        for i, text in enumerate(texts):
            if not text.strip():
                results.append([0.0] * self._dimension)
            else:
                non_empty_indices.append(i)
                non_empty_texts.append(text)
        if non_empty_texts:
            vecs = model.encode(non_empty_texts, normalize_embeddings=True, batch_size=32)
            if not isinstance(vecs, np.ndarray):
                vecs = np.array(vecs, dtype=np.float32)
            vecs = vecs.astype(np.float32)
            # Normalize each
            norms = np.linalg.norm(vecs, axis=1, keepdims=True)
            norms = np.where(norms > 1e-8, norms, 1.0)
            vecs = vecs / norms
            for idx, vec in zip(non_empty_indices, vecs):
                # Pad results list if needed
                while len(results) <= idx:
                    results.append([0.0] * self._dimension)
                results[idx] = vec.tolist()
        return results

    # ── Search ─────────────────────────────────────────────────────────────

    def cosine_search(self, query_vec: list[float], candidates: list[tuple[str, list[float]]],
                      top_k: int = 10) -> list[tuple[str, float]]:
        """Find top_k most similar candidates by cosine similarity.

        Args:
            query_vec: Query embedding vector.
            candidates: List of (id, embedding) pairs.
            top_k: Number of results to return.

        Returns:
            List of (id, similarity_score) sorted by score descending.
        """
        if not candidates or not query_vec:
            return []
        query = np.array(query_vec, dtype=np.float32)
        query_norm = np.linalg.norm(query)
        if query_norm < 1e-8:
            return []
        query = query / query_norm

        ids = [c[0] for c in candidates]
        vecs = np.array([c[1] for c in candidates], dtype=np.float32)
        # Normalize candidate vectors
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms = np.where(norms > 1e-8, norms, 1.0)
        vecs = vecs / norms

        # Cosine similarity = dot product of normalized vectors
        similarities = vecs @ query
        # Get top_k indices
        k = min(top_k, len(similarities))
        top_indices = np.argpartition(similarities, -k)[-k:]
        top_indices = top_indices[np.argsort(similarities[top_indices])[::-1]]

        return [(ids[i], float(similarities[i])) for i in top_indices]

    # ── Cache Management ───────────────────────────────────────────────────

    def _cache_key(self, text: str) -> str:
        """Simple hash key for cache lookup."""
        import hashlib
        return hashlib.md5(text.encode("utf-8")).hexdigest()

    def _put_cache(self, key: str, vec: np.ndarray) -> None:
        self._cache[key] = (vec, time.time())
        self._cache_order.append(key)
        # Evict oldest if over capacity
        while len(self._cache) > self._cache_size and self._cache_order:
            oldest = self._cache_order.pop(0)
            self._cache.pop(oldest, None)

    def _promote_cache(self, key: str) -> None:
        if key in self._cache_order:
            self._cache_order.remove(key)
            self._cache_order.append(key)

    def clear_cache(self) -> None:
        self._cache.clear()
        self._cache_order.clear()

    @property
    def dimension(self) -> int:
        return self._dimension

    @property
    def model_name(self) -> str:
        return self._model_name
