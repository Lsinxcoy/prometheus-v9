"""Prometheus V9 — Hybrid Search: RRF three-way fusion (FTS + Vector + Graph) + MMR diversity.

Based on TREC 2025 RAG Track winning approach: BM25+Dense+Graph → RRF(k=60) → MMR post-processing.
"""

from __future__ import annotations

import logging
import math
from typing import Any

from prometheus_v9.graph import KnowledgeGraph
from prometheus_v9.schema import MemoryLayer, Node
from prometheus_v9.store import SQLiteStore
from prometheus_v9.vector import VectorEngine

logger = logging.getLogger(__name__)


class HybridSearch:
    """Three-way RRF fusion search with MMR diversity post-processing."""

    def __init__(self, store: SQLiteStore, vector: VectorEngine, graph: KnowledgeGraph,
                 rrf_k: int = 60, mmr_lambda: float = 0.5, max_results: int = 20) -> None:
        self._store = store
        self._vector = vector
        self._graph = graph
        self._rrf_k = rrf_k
        self._mmr_lambda = mmr_lambda
        self._max_results = max_results

    # ── Main Search ────────────────────────────────────────────────────────

    def search(self, query: str, top_k: int = 10, layer: MemoryLayer | None = None,
               time_from: float | None = None, time_to: float | None = None,
               min_importance: float = 0.0) -> list[tuple[Node, float]]:
        """Execute three-way hybrid search with RRF fusion and MMR diversity.

        Returns: [(Node, combined_score), ...] sorted by score descending.
        """
        # 1. FTS (BM25-like) search
        fts_results = self._fts_search(query, top_k * 3)
        # 2. Vector similarity search
        vec_results = self._vector_search(query, top_k * 3)
        # 3. Graph expansion search
        graph_results = self._graph_search(fts_results + vec_results, top_k * 2)

        # RRF fusion
        fused = self._rrf_fuse(fts_results, vec_results, graph_results)

        # Filter by layer, time, importance
        filtered = self._apply_filters(fused, layer, time_from, time_to, min_importance)

        # MMR diversity post-processing
        diverse = self._mmr_diversify(filtered, top_k)

        return diverse

    # ── FTS Search ─────────────────────────────────────────────────────────

    def _fts_search(self, query: str, limit: int) -> list[tuple[Node, int]]:
        """Full-text search returning (node, rank_position)."""
        try:
            nodes = self._store.search_fts(query, limit=limit)
            return [(node, rank + 1) for rank, node in enumerate(nodes)]
        except Exception as e:
            logger.warning(f"FTS search failed for '{query}': {e}")
            return []

    # ── Vector Search ──────────────────────────────────────────────────────

    def _vector_search(self, query: str, limit: int) -> list[tuple[Node, int]]:
        """Vector similarity search returning (node, rank_position)."""
        try:
            query_vec = self._vector.embed(query)
            # Get all nodes with embeddings from store
            all_nodes = self._store.get_nodes_by_layer(MemoryLayer.WORKING, limit=500)
            all_nodes += self._store.get_nodes_by_layer(MemoryLayer.EPISODIC, limit=500)
            all_nodes += self._store.get_nodes_by_layer(MemoryLayer.SEMANTIC, limit=500)
            # Filter to nodes with embeddings
            candidates: list[tuple[str, list[float]]] = []
            node_map: dict[str, Node] = {}
            for node in all_nodes:
                emb = node.get_embedding(self._vector.dimension)
                if emb:
                    candidates.append((node.hex_id, emb))
                    node_map[node.hex_id] = node
            if not candidates:
                return []
            # Cosine search
            top_ids = self._vector.cosine_search(query_vec, candidates, top_k=limit)
            return [(node_map[nid], rank + 1) for rank, (nid, _) in enumerate(top_ids)]
        except Exception as e:
            logger.warning(f"Vector search failed for '{query}': {e}")
            return []

    # ── Graph Search ───────────────────────────────────────────────────────

    def _graph_search(self, seed_results: list[tuple[Node, int]],
                      limit: int) -> list[tuple[Node, int]]:
        """Expand seed results via graph neighbors, returning (node, rank)."""
        if not seed_results:
            return []
        expanded: dict[str, int] = {}  # node_id → best_rank
        for node, rank in seed_results[:5]:  # Expand top 5 seeds only
            neighbors = self._graph.get_neighbors(node.hex_id, direction="both")
            for i, neighbor_id in enumerate(neighbors[:limit]):
                neighbor_rank = rank + i + 1
                if neighbor_id not in expanded or expanded[neighbor_id] > neighbor_rank:
                    expanded[neighbor_id] = neighbor_rank
        # Load nodes from store
        results: list[tuple[Node, int]] = []
        for node_id, rank in sorted(expanded.items(), key=lambda x: x[1])[:limit]:
            try:
                node = self._store.get_node(bytes.fromhex(node_id))
                if node:
                    results.append((node, rank))
            except Exception:
                continue
        return results

    # ── RRF Fusion ─────────────────────────────────────────────────────────

    def _rrf_fuse(self, fts: list[tuple[Node, int]], vec: list[tuple[Node, int]],
                  graph: list[tuple[Node, int]]) -> list[tuple[Node, float]]:
        """Reciprocal Rank Fusion: score = Σ 1/(k + rank_i).

        RRF is rank-based, not score-based, so it's robust to score distribution differences.
        """
        scores: dict[str, float] = {}
        node_map: dict[str, Node] = {}
        k = self._rrf_k

        for node, rank in fts:
            nid = node.hex_id
            scores[nid] = scores.get(nid, 0.0) + 1.0 / (k + rank)
            node_map[nid] = node

        for node, rank in vec:
            nid = node.hex_id
            scores[nid] = scores.get(nid, 0.0) + 1.0 / (k + rank)
            node_map[nid] = node

        for node, rank in graph:
            nid = node.hex_id
            scores[nid] = scores.get(nid, 0.0) + 1.0 / (k + rank)
            node_map[nid] = node

        # Sort by fused score
        sorted_ids = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return [(node_map[nid], score) for nid, score in sorted_ids]

    # ── Filters ────────────────────────────────────────────────────────────

    def _apply_filters(self, results: list[tuple[Node, float]],
                       layer: MemoryLayer | None = None,
                       time_from: float | None = None,
                       time_to: float | None = None,
                       min_importance: float = 0.0) -> list[tuple[Node, float]]:
        """Apply layer, temporal, and importance filters."""
        filtered = []
        for node, score in results:
            if layer and node.layer != layer:
                continue
            if time_from is not None and node.valid_to < time_from:
                continue
            if time_to is not None and node.valid_from > time_to:
                continue
            if node.importance < min_importance:
                continue
            filtered.append((node, score))
        return filtered

    # ── MMR Diversity ──────────────────────────────────────────────────────

    def _mmr_diversify(self, results: list[tuple[Node, float]],
                       top_k: int) -> list[tuple[Node, float]]:
        """Maximal Marginal Relevance: balance relevance vs diversity.

        MMR = λ * Sim(q, d) - (1-λ) * max[Sim(d, d_j) for d_j in selected]
        """
        if not results or top_k <= 0:
            return []
        if len(results) <= top_k:
            return results

        selected: list[tuple[Node, float]] = [results[0]]  # Always pick top result
        remaining = list(results[1:])

        while len(selected) < top_k and remaining:
            best_idx = 0
            best_mmr = -float("inf")

            for i, (candidate, cand_score) in enumerate(remaining):
                # Relevance component
                relevance = cand_score
                # Diversity component: max similarity to already selected
                max_sim = 0.0
                for sel_node, _ in selected:
                    sim = self._content_similarity(candidate.content, sel_node.content)
                    max_sim = max(max_sim, sim)
                # MMR score
                mmr = self._mmr_lambda * relevance - (1 - self._mmr_lambda) * max_sim
                if mmr > best_mmr:
                    best_mmr = mmr
                    best_idx = i

            selected.append(remaining.pop(best_idx))

        return selected

    def _content_similarity(self, text_a: str, text_b: str) -> float:
        """Simple Jaccard word overlap as content similarity proxy."""
        if not text_a or not text_b:
            return 0.0
        words_a = set(text_a.lower().split())
        words_b = set(text_b.lower().split())
        intersection = words_a & words_b
        union = words_a | words_b
        if not union:
            return 0.0
        return len(intersection) / len(union)
