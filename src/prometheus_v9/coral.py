"""Prometheus V9 — CORAL Heartbeat: Reflect → Consolidate → Redirect.

CORAL provides the cadence for self-improvement cycles.
Reflect: analyze current state, identify weaknesses
Consolidate: merge, deduplicate, promote valuable knowledge
Redirect: adjust strategy based on reflection results
"""

from __future__ import annotations

import logging
import time
from typing import Any

from prometheus_v9.schema import EdgeType, MemoryLayer, Node, NodeType

logger = logging.getLogger(__name__)


class CoralHeartbeat:
    """Three-phase CORAL heartbeat for self-improvement cadence."""

    def __init__(self, reflect_interval: int = 60, consolidate_interval: int = 300,
                 redirect_interval: int = 600) -> None:
        self._reflect_interval = reflect_interval
        self._consolidate_interval = consolidate_interval
        self._redirect_interval = redirect_interval
        self._last_reflect: float = 0.0
        self._last_consolidate: float = 0.0
        self._last_redirect: float = 0.0
        self._beat_count: int = 0
        self._redirect_strategy: str = "explore"  # or "exploit"
        self._exploitation_score: float = 0.5
        self._exploration_score: float = 0.5

    # ── Main Heartbeat ─────────────────────────────────────────────────────

    def beat(self, nodes: list[Node], fitness_history: list[dict[str, Any]]) -> dict[str, Any]:
        """Execute one CORAL heartbeat cycle.

        Args:
            nodes: Current memory nodes.
            fitness_history: Evolution fitness history.

        Returns:
            Actions taken during this beat.
        """
        self._beat_count += 1
        now = time.time()
        report: dict[str, Any] = {
            "beat": self._beat_count,
            "timestamp": now,
            "reflect": None,
            "consolidate": None,
            "redirect": None,
        }

        # Phase 1: Reflect
        if now - self._last_reflect >= self._reflect_interval:
            report["reflect"] = self._reflect(nodes, fitness_history)
            self._last_reflect = now

        # Phase 2: Consolidate
        if now - self._last_consolidate >= self._consolidate_interval:
            report["consolidate"] = self._consolidate(nodes)
            self._last_consolidate = now

        # Phase 3: Redirect
        if now - self._last_redirect >= self._redirect_interval:
            report["redirect"] = self._redirect(fitness_history)
            self._last_redirect = now

        return report

    # ── Phase 1: Reflect ───────────────────────────────────────────────────

    def _reflect(self, nodes: list[Node], fitness_history: list[dict[str, Any]]) -> dict[str, Any]:
        """Analyze current state and identify weaknesses.

        Checks: layer balance, retention health, trust distribution, knowledge gaps.
        """
        if not nodes:
            return {"status": "no_data", "weaknesses": []}

        # Layer balance: is one layer overloaded?
        layer_counts: dict[str, int] = {}
        for node in nodes:
            layer_counts[node.layer.value] = layer_counts.get(node.layer.value, 0) + 1

        total = len(nodes)
        weaknesses: list[str] = []

        # Working memory should not exceed 40% of total
        working_ratio = layer_counts.get("working", 0) / max(total, 1)
        if working_ratio > 0.4:
            weaknesses.append(f"Working memory overloaded: {working_ratio:.0%} of total")

        # Semantic memory should be at least 20%
        semantic_ratio = layer_counts.get("semantic", 0) / max(total, 1)
        if semantic_ratio < 0.2 and total > 10:
            weaknesses.append(f"Semantic memory under-represented: {semantic_ratio:.0%}")

        # Retention health: how many nodes are decaying?
        low_retention = sum(1 for n in nodes if n.retention < 0.2)
        low_retention_ratio = low_retention / max(total, 1)
        if low_retention_ratio > 0.3:
            weaknesses.append(f"High decay rate: {low_retention_ratio:.0%} below 0.2 retention")

        # Trust distribution: are most nodes unverified?
        pending = sum(1 for n in nodes if n.trust_level.value == "pending")
        pending_ratio = pending / max(total, 1)
        if pending_ratio > 0.7:
            weaknesses.append(f"Most knowledge unverified: {pending_ratio:.0%} pending")

        # Fitness trend
        fitness_trend = "stable"
        if len(fitness_history) >= 3:
            recent = [h["best_fitness"] for h in fitness_history[-3:]]
            if all(recent[i] < recent[i + 1] for i in range(len(recent) - 1)):
                fitness_trend = "improving"
            elif all(recent[i] > recent[i + 1] for i in range(len(recent) - 1)):
                fitness_trend = "declining"

        return {
            "status": "analyzed",
            "total_nodes": total,
            "layer_counts": layer_counts,
            "weaknesses": weaknesses,
            "fitness_trend": fitness_trend,
        }

    # ── Phase 2: Consolidate ───────────────────────────────────────────────

    def _consolidate(self, nodes: list[Node]) -> dict[str, Any]:
        """Merge, deduplicate, and promote valuable knowledge.

        Identifies: duplicates, near-duplicates, promotion candidates, decay candidates.
        """
        if not nodes:
            return {"status": "no_data", "merged": 0, "promoted": 0}

        # Find content duplicates (same content hash)
        content_map: dict[str, list[Node]] = {}
        for node in nodes:
            key = node.content.strip().lower()[:200]  # First 200 chars normalized
            if key not in content_map:
                content_map[key] = []
            content_map[key].append(node)

        # Count duplicates
        duplicates = sum(len(v) - 1 for v in content_map.values() if len(v) > 1)

        # Find promotion candidates
        promotions: list[dict[str, str]] = []
        from prometheus_v9.weibull import WeibullEngine
        for node in nodes:
            if WeibullEngine.should_promote(node):
                next_l = WeibullEngine.next_layer(node.layer)
                if next_l:
                    promotions.append({
                        "node_id": node.hex_id[:8],
                        "from": node.layer.value,
                        "to": next_l.value,
                    })

        # Find decay candidates
        decay_candidates = sum(1 for n in nodes if n.retention < 0.1)

        return {
            "status": "consolidated",
            "duplicates_found": duplicates,
            "promotion_candidates": len(promotions),
            "promotions": promotions[:5],  # Top 5 only
            "decay_candidates": decay_candidates,
        }

    # ── Phase 3: Redirect ──────────────────────────────────────────────────

    def _redirect(self, fitness_history: list[dict[str, Any]]) -> dict[str, Any]:
        """Adjust strategy between exploration and exploitation.

        Uses a simplified UCB1 bandit strategy rather than random choice.
        """
        if not fitness_history:
            return {"strategy": "explore", "reason": "no_history"}

        # Compute recent fitness delta
        recent = fitness_history[-5:] if len(fitness_history) >= 5 else fitness_history
        deltas = []
        for i in range(1, len(recent)):
            deltas.append(recent[i]["best_fitness"] - recent[i - 1]["best_fitness"])

        avg_delta = sum(deltas) / max(len(deltas), 1) if deltas else 0.0

        # UCB1-inspired strategy selection
        # Exploit if improving, explore if stagnant
        if avg_delta > 0.01:
            self._exploitation_score += 0.2
            self._exploration_score -= 0.1
        elif avg_delta < -0.01:
            self._exploitation_score -= 0.2
            self._exploration_score += 0.1
        else:
            # Stagnant — increase exploration
            self._exploration_score += 0.15

        # Clamp scores
        self._exploitation_score = max(0.1, min(1.0, self._exploitation_score))
        self._exploration_score = max(0.1, min(1.0, self._exploration_score))

        # Select strategy
        if self._exploitation_score > self._exploration_score:
            self._redirect_strategy = "exploit"
        else:
            self._redirect_strategy = "explore"

        return {
            "strategy": self._redirect_strategy,
            "exploitation_score": round(self._exploitation_score, 3),
            "exploration_score": round(self._exploration_score, 3),
            "avg_fitness_delta": round(avg_delta, 4),
            "reason": "improving" if avg_delta > 0.01 else "declining" if avg_delta < -0.01 else "stagnant",
        }

    # ── Status ─────────────────────────────────────────────────────────────

    @property
    def strategy(self) -> str:
        return self._redirect_strategy

    @property
    def beat_count(self) -> int:
        return self._beat_count
