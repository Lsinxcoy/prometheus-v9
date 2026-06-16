"""Prometheus V9 — Knowledge Graph with NetworkX + community detection + Hallway.

Hallway: cross-agent knowledge exchange pathway. When agents share memories,
a HALLWAY edge connects their respective nodes, enabling cross-pollination.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

import networkx as nx

from prometheus_v9.schema import Edge, EdgeType, Node, NodeType

logger = logging.getLogger(__name__)


class KnowledgeGraph:
    """NetworkX-backed knowledge graph with community detection and Hallway paths."""

    def __init__(self) -> None:
        self._graph = nx.DiGraph()
        self._lock = threading.RLock()
        self._node_cache: dict[str, Node] = {}
        self._communities: dict[str, int] = {}
        self._community_stale = True

    # ── Node Operations ────────────────────────────────────────────────────

    def add_node(self, node: Node) -> None:
        with self._lock:
            self._graph.add_node(
                node.hex_id,
                type=node.type.value,
                layer=node.layer.value,
                importance=node.importance,
                confidence=node.confidence,
                content_preview=node.content[:100],
            )
            self._node_cache[node.hex_id] = node
            self._community_stale = True

    def remove_node(self, node_id: str) -> None:
        with self._lock:
            if self._graph.has_node(node_id):
                self._graph.remove_node(node_id)
            self._node_cache.pop(node_id, None)
            self._community_stale = True

    def get_node(self, node_id: str) -> Node | None:
        return self._node_cache.get(node_id)

    def has_node(self, node_id: str) -> bool:
        return self._graph.has_node(node_id)

    # ── Edge Operations ────────────────────────────────────────────────────

    def add_edge(self, edge: Edge) -> None:
        with self._lock:
            src = edge.source_id.hex()
            tgt = edge.target_id.hex()
            self._graph.add_edge(
                src, tgt,
                type=edge.type.value,
                weight=edge.weight,
                edge_id=edge.hex_id,
            )

    def remove_edge(self, source_id: str, target_id: str) -> None:
        with self._lock:
            if self._graph.has_edge(source_id, target_id):
                self._graph.remove_edge(source_id, target_id)

    def get_neighbors(self, node_id: str, direction: str = "both",
                      edge_type: EdgeType | None = None) -> list[str]:
        with self._lock:
            if not self._graph.has_node(node_id):
                return []
            result: set[str] = set()
            if direction in ("outgoing", "both"):
                for _, tgt, data in self._graph.out_edges(node_id, data=True):
                    if edge_type is None or data.get("type") == edge_type.value:
                        result.add(tgt)
            if direction in ("incoming", "both"):
                for src, _, data in self._graph.in_edges(node_id, data=True):
                    if edge_type is None or data.get("type") == edge_type.value:
                        result.add(src)
            return list(result)

    # ── Community Detection ────────────────────────────────────────────────

    def detect_communities(self) -> dict[str, int]:
        """Louvain community detection on the undirected projection."""
        with self._lock:
            if not self._community_stale and self._communities:
                return self._communities
            if self._graph.number_of_nodes() < 2:
                self._communities = {}
                self._community_stale = False
                return self._communities
            try:
                undirected = self._graph.to_undirected()
                communities = nx.community.louvain_communities(undirected, seed=42)
                self._communities = {}
                for community_id, members in enumerate(communities):
                    for node_id in members:
                        self._communities[node_id] = community_id
                self._community_stale = False
                logger.info(f"Detected {len(communities)} communities across {len(self._communities)} nodes")
            except Exception as e:
                logger.error(f"Community detection failed: {e}")
                self._communities = {}
            return self._communities

    def get_community(self, node_id: str) -> int | None:
        if self._community_stale:
            self.detect_communities()
        return self._communities.get(node_id)

    def get_community_members(self, community_id: int) -> list[str]:
        if self._community_stale:
            self.detect_communities()
        return [nid for nid, cid in self._communities.items() if cid == community_id]

    # ── Path & Hallway ─────────────────────────────────────────────────────

    def shortest_path(self, source_id: str, target_id: str) -> list[str]:
        """Find shortest path between two nodes."""
        with self._lock:
            try:
                undirected = self._graph.to_undirected()
                return nx.shortest_path(undirected, source_id, target_id)
            except (nx.NetworkXNoPath, nx.NodeNotFound):
                return []

    def hallway_candidates(self, source_id: str, max_hops: int = 3) -> list[tuple[str, int]]:
        """Find nodes reachable within max_hops that are in different communities.

        These are candidates for Hallway edges — cross-community knowledge bridges.
        Returns: [(node_id, hop_distance), ...]
        """
        with self._lock:
            if not self._graph.has_node(source_id):
                return []
            source_community = self.get_community(source_id)
            undirected = self._graph.to_undirected()
            candidates: list[tuple[str, int]] = []
            try:
                lengths = nx.single_source_shortest_path_length(undirected, source_id, cutoff=max_hops)
                for node_id, dist in lengths.items():
                    if node_id == source_id:
                        continue
                    node_comm = self.get_community(node_id)
                    if node_comm is not None and node_comm != source_community:
                        candidates.append((node_id, dist))
            except Exception as e:
                logger.error(f"Hallway candidate search failed: {e}")
            # Sort by distance (closer first)
            candidates.sort(key=lambda x: x[1])
            return candidates

    def create_hallway(self, source_id: str, target_id: str, weight: float = 0.5) -> Edge:
        """Create a Hallway edge between two cross-community nodes."""
        edge = Edge(
            source_id=bytes.fromhex(source_id),
            target_id=bytes.fromhex(target_id),
            type=EdgeType.HALLWAY,
            weight=weight,
        )
        self.add_edge(edge)
        logger.info(f"Hallway created: {source_id[:8]}... → {target_id[:8]}... (weight={weight})")
        return edge

    # ── Centrality & Statistics ────────────────────────────────────────────

    def importance_ranking(self, top_k: int = 10) -> list[tuple[str, float]]:
        """PageRank-based importance ranking of nodes."""
        with self._lock:
            if self._graph.number_of_nodes() < 2:
                return []
            try:
                undirected = self._graph.to_undirected()
                pr = nx.pagerank(undirected, max_iter=50)
                ranked = sorted(pr.items(), key=lambda x: x[1], reverse=True)
                return ranked[:top_k]
            except Exception as e:
                logger.error(f"PageRank computation failed: {e}")
                return []

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "nodes": self._graph.number_of_nodes(),
                "edges": self._graph.number_of_edges(),
                "communities": len(set(self._communities.values())) if self._communities else 0,
                "density": nx.density(self._graph) if self._graph.number_of_nodes() > 1 else 0.0,
                "is_connected": nx.is_connected(self._graph.to_undirected()) if self._graph.number_of_nodes() > 0 else False,
            }

    # ── Bulk Load ──────────────────────────────────────────────────────────

    def load_from_store(self, nodes: list[Node], edges: list[Edge]) -> None:
        """Bulk load nodes and edges into the graph."""
        with self._lock:
            for node in nodes:
                self._graph.add_node(
                    node.hex_id,
                    type=node.type.value,
                    layer=node.layer.value,
                    importance=node.importance,
                    confidence=node.confidence,
                    content_preview=node.content[:100],
                )
                self._node_cache[node.hex_id] = node
            for edge in edges:
                src = edge.source_id.hex()
                tgt = edge.target_id.hex()
                if self._graph.has_node(src) and self._graph.has_node(tgt):
                    self._graph.add_edge(
                        src, tgt,
                        type=edge.type.value,
                        weight=edge.weight,
                        edge_id=edge.hex_id,
                    )
            self._community_stale = True
            logger.info(f"Loaded {len(nodes)} nodes and {len(edges)} edges into graph")

    def clear(self) -> None:
        with self._lock:
            self._graph.clear()
            self._node_cache.clear()
            self._communities.clear()
            self._community_stale = True
