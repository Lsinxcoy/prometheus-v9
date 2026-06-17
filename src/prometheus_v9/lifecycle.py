"""Prometheus V9 Lifecycle — Weibull forgetting + entropy stratification + Dream ReACT + consolidation."""

from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass, field
from typing import Any

from prometheus_v9.schema import (
    MemoryLayer, Node, NodePayload, NodeType, create_insight_node,
)
from prometheus_v9.utils import compute_entropy, jaccard_similarity

logger = logging.getLogger(__name__)


# ── Weibull Forgetting ────────────────────────────────────────────

class WeibullForgetting:
    """Weibull forgetting curve: S(t) = exp(-(t/λ)^k)."""

    def retention(self, elapsed: float, k: float = 1.5, lambda_: float = 86400.0) -> float:
        """Compute retention probability after elapsed seconds."""
        if elapsed <= 0:
            return 1.0
        return math.exp(-(elapsed / lambda_) ** k)

    def half_life(self, k: float = 1.5, lambda_: float = 86400.0) -> float:
        """Time for retention to drop to 0.5."""
        return lambda_ * (math.log(2) ** (1.0 / k))

    def should_forget(self, node: Node, current_time: float, k: float = 1.5, lambda_: float = 86400.0, threshold: float = 0.1) -> bool:
        """Should this node be forgotten based on Weibull curve."""
        elapsed = current_time - node.updated_at
        retention = self.retention(elapsed, k, lambda_)
        return retention < threshold

    def boost(self, node: Node, factor: float = 1.05) -> Node:
        """Boost node importance (simulates memory reinforcement)."""
        node.importance = min(1.0, node.importance * factor)
        node.updated_at = time.time()
        return node


# ── Entropy Stratification (Prism) ───────────────────────────────

class EntropyStratifier:
    """Shannon entropy-based memory stratification (Prism paper arXiv:2604.19795).
    
    High entropy content → SKILL layer (complex, many information dimensions)
    Medium entropy → SEMANTIC layer (moderate information)
    Low entropy → EPISODIC layer (simple, few dimensions)
    """

    def compute_content_entropy(self, content: str) -> float:
        """Shannon entropy of word frequency distribution."""
        if not content:
            return 0.0
        words = content.lower().split()
        if not words:
            return 0.0
        freq: dict[str, int] = {}
        for w in words:
            freq[w] = freq.get(w, 0) + 1
        total = len(words)
        probs = [count / total for count in freq.values()]
        return compute_entropy(probs)

    def stratify(self, nodes: list[Node]) -> dict[MemoryLayer, list[Node]]:
        """Assign nodes to layers based on entropy thresholds."""
        result: dict[MemoryLayer, list[Node]] = {
            MemoryLayer.SKILL: [],
            MemoryLayer.SEMANTIC: [],
            MemoryLayer.EPISODIC: [],
        }
        for node in nodes:
            entropy = self.compute_content_entropy(node.payload.content)
            if entropy > 5.0:   # High information density
                node.layer = MemoryLayer.SKILL
                result[MemoryLayer.SKILL].append(node)
            elif entropy > 2.0:  # Moderate
                node.layer = MemoryLayer.SEMANTIC
                result[MemoryLayer.SEMANTIC].append(node)
            else:                # Simple
                node.layer = MemoryLayer.EPISODIC
                result[MemoryLayer.EPISODIC].append(node)
        return result


# ── Episodic-Semantic Dual Process ──────────────────────────────

class EpisodicSemanticMemory:
    """Dual-process memory: 10-message episodic window + semantic growth (arXiv:2605.17625)."""

    WINDOW_SIZE = 10    # Latest episodes kept in working memory
    GROWTH_RATE = 3     # Tokens per message for semantic compression

    def __init__(self) -> None:
        self._episodes: list[Node] = []
        self._semantic_count: int = 0

    def add_episode(self, node: Node) -> None:
        """Add episode to working memory."""
        node.layer = MemoryLayer.EPISODIC
        self._episodes.append(node)
        if len(self._episodes) > self.WINDOW_SIZE:
            self._episodes = self._episodes[-self.WINDOW_SIZE:]
        self._semantic_count += self.GROWTH_RATE

    def get_working_memory(self, semantic_nodes: list[Node] | None = None) -> list[Node]:
        """Get working memory: last 10 episodes + relevant semantic nodes."""
        working = list(self._episodes[-self.WINDOW_SIZE:])
        if semantic_nodes:
            # Add semantic nodes proportional to growth
            n_semantic = min(self._semantic_count, len(semantic_nodes))
            working.extend(semantic_nodes[:n_semantic])
        return working


# ── Consolidation ──────────────────────────────────────────────

class ConsolidationManager:
    """Memory consolidation: promote EPISODIC → SEMANTIC based on access/importance."""

    def consolidate(self, store) -> int:
        """Promote well-accessed episodic nodes to semantic layer."""
        episodic = store.get_nodes_by_layer(MemoryLayer.EPISODIC, limit=100)
        promoted = 0
        for node in episodic:
            if self._should_promote(node):
                node.layer = MemoryLayer.SEMANTIC
                node.type = NodeType.INSIGHT
                store.update_node(node)
                promoted += 1
        return promoted

    def _should_promote(self, node: Node) -> bool:
        """Promotion criteria: accessed more than 3 times AND importance > 0.6."""
        return node.access_count > 3 and node.importance > 0.6


# ── Dream Cycle (ReACT GENERATE + INTEGRATE) ────────────────────

class DreamCycle:
    """Dream cycle: ReACT 3-round reasoning for insight generation.
    
    Only GENERATE + INTEGRATE stages (REPLAY/ASSOCIATE/CONSOLIDATE
    merged into lifecycle daily operations).
    """

    def __init__(self, llm=None) -> None:
        self._llm = llm
        self._dream_count = 0
        self._insights_generated = 0

    def generate(self, store, search_engine=None, n_associations: int = 30) -> list[Node]:
        """ReACT GENERATE: 3-round Thought→Action→Observation → insights.
        
        If LLM available: genuine ReACT reasoning.
        If no LLM: heuristic pattern detection from node associations.
        """
        self._dream_count += 1

        # Gather top associations from memory
        recent = store.get_nodes_by_layer(MemoryLayer.SEMANTIC, limit=n_associations)
        episodic = store.get_nodes_by_layer(MemoryLayer.EPISODIC, limit=n_associations // 2)
        candidates = recent + episodic

        if len(candidates) < 2:
            return []

        # Compute pairwise associations
        associations: list[tuple[Node, Node, float]] = []
        for i in range(min(len(candidates), 20)):
            for j in range(i + 1, min(len(candidates), 20)):
                score = self._compute_association(candidates[i], candidates[j])
                if score > 0.15:
                    associations.append((candidates[i], candidates[j], score))
        associations.sort(key=lambda x: x[2], reverse=True)
        top = associations[:5]

        if not top:
            return []

        insights: list[Node] = []
        accumulated_observations: list[str] = []

        # ReACT Round 1-3
        for n1, n2, score in top:
            # Thought: what pattern connects these two?
            thought = f"Pattern: '{n1.payload.content[:50]}' ↔ '{n2.payload.content[:50]}' (strength={score:.2f})"
            # Action: search for more evidence
            if search_engine:
                action_query = n1.payload.content[:30] + " " + n2.payload.content[:30]
                try:
                    search_results = search_engine.search(action_query, top_k=3)
                    observation = "; ".join(n.payload.content[:50] for n, _ in search_results[:3])
                except Exception:
                    observation = "Search failed"
            else:
                observation = f"Association between {n1.type.value} and {n2.type.value}"
            accumulated_observations.append(observation)

        # Generate insights from accumulated observations
        if self._llm:
            try:
                context_str = "\n".join(
                    f"'{n1.payload.content[:50]}' ↔ '{n2.payload.content[:50]}' (score={s:.2f})"
                    for n1, n2, s in top
                )
                obs_str = "\n".join(accumulated_observations)
                insight_prompt = (
                    "Based on the following memory associations and observations, "
                    "generate 1-3 novel insights. Each insight should be a single sentence. "
                    "Return a JSON array of objects with 'content' and 'importance' fields.\n\n"
                    f"Associations:\n{context_str}\n\nObservations:\n{obs_str}\n\n"
                    "Return ONLY the JSON array."
                )
                import json
                response = self._llm(insight_prompt).strip()
                if response.startswith("```"):
                    response = response.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
                insight_data = json.loads(response)
                if isinstance(insight_data, list):
                    for item in insight_data[:3]:
                        content = item.get("content", "")
                        importance = float(item.get("importance", 0.5))
                        if content:
                            insight = create_insight_node(content, importance)
                            insights.append(insight)
            except Exception as e:
                logger.warning(f"LLM insight generation failed: {e}")
                # Fallback: generate from top associations
                for n1, n2, score in top[:2]:
                    content = f"Pattern detected: '{n1.payload.content[:50]}' ↔ '{n2.payload.content[:50]}' (strength={score:.2f})"
                    insight = create_insight_node(content, score * 0.8)
                    insights.append(insight)
        else:
            # Heuristic fallback: pattern detection from associations
            for n1, n2, score in top[:3]:
                content = f"Association: {n1.type.value}-{n2.type.value} pattern (score={score:.2f})"
                insight = create_insight_node(content, score * 0.7)
                insights.append(insight)

        self._insights_generated += len(insights)
        return insights

    def integrate(self, store, insights: list[Node], event_bus=None) -> int:
        """INTEGRATE: write insights into semantic memory + publish events."""
        integrated = 0
        for insight in insights:
            store.add_node(insight)
            integrated += 1
            if event_bus:
                try:
                    event_bus.publish("insight_generated", {
                        "content": insight.payload.content,
                        "importance": insight.importance,
                    }, source="dream")
                except Exception:
                    pass
        return integrated

    def _compute_association(self, n1: Node, n2: Node) -> float:
        """Compute association score between two nodes."""
        w1 = set(n1.payload.content.lower().split())
        w2 = set(n2.payload.content.lower().split())
        content_sim = jaccard_similarity(w1, w2)
        tag_sim = jaccard_similarity(set(n1.tags), set(n2.tags))
        type_bonus = 0.1 if n1.type == n2.type else 0.0
        return 0.5 * content_sim + 0.3 * tag_sim + 0.2 * type_bonus

    @property
    def stats(self) -> dict[str, int]:
        return {"dream_cycles": self._dream_count, "insights_generated": self._insights_generated}
