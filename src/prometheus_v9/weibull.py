"""Prometheus V9 — Weibull forgetting curve + Cognitive Sleep Cycle.

Based on:
- Weibull retention: R(t) = importance * exp(-(t/λ)^k)
- Cognitive Sleep Cycle (maenifold): Integrate → Decay → Synthesize
- Mnemo project: Layer-specific β (k) parameters from 35 ablation experiments
- Recall reinforcement: consecutive_hits boost retention
- Soft decay: reduces retrieval ranking weight, never deletes
"""

from __future__ import annotations

import logging
import math
import time
from typing import Any

from prometheus_v9.schema import (
    MemoryLayer, Node, WEIBULL_DEFAULTS, WeibullParams,
)

logger = logging.getLogger(__name__)


class WeibullEngine:
    """Weibull forgetting curve computation and Cognitive Sleep Cycle orchestration."""

    def __init__(self) -> None:
        self._last_sleep: float = 0.0
        self._sleep_count: int = 0

    # ── Retention Computation ──────────────────────────────────────────────

    @staticmethod
    def retention(age_days: float, lam: float, k: float, importance: float = 0.5,
                  consecutive_hits: int = 0) -> float:
        """Compute Weibull retention score.

        R(t) = importance * exp(-(t/λ)^k) * (1 + 0.2 * min(consecutive_hits, 20))

        The consecutive_hits factor models the spacing effect:
        repeated access within a short period strengthens memory.
        """
        if age_days <= 0:
            return min(1.0, importance)
        raw = math.exp(-((age_days / lam) ** k))
        recall_boost = 1.0 + min(consecutive_hits, 20) * 0.2
        return min(1.0, importance * raw * recall_boost)

    @staticmethod
    def half_life(lam: float, k: float) -> float:
        """Compute the time at which retention drops to 0.5 (half-life in days).

        t_half = λ * (ln(2))^(1/k)
        """
        return lam * (math.log(2) ** (1.0 / k)) if k > 0 else float("inf")

    @staticmethod
    def effective_weight(node: Node) -> float:
        """Compute the effective retrieval weight for a node.

        Combines importance, Weibull retention, and trust level.
        Soft decay: this weight is used for ranking, not deletion.
        """
        ret = node.retention
        # Trust multiplier: VERIFIED > HIGH_SIGNAL > PENDING
        trust_mult = {
            "verified": 1.3,
            "high_signal": 1.1,
            "pending": 1.0,
        }.get(node.trust_level.value, 1.0)
        # Layer depth bonus: deeper layers are more stable
        layer_bonus = {
            "archive": 0.8,     # Archive is old but stable
            "procedural": 1.2,  # Skills are highly valuable
            "semantic": 1.1,    # Semantic knowledge is reliable
            "episodic": 1.0,    # Neutral
            "working": 0.9,     # Working memory is volatile
        }.get(node.layer.value, 1.0)
        return min(1.0, ret * trust_mult * layer_bonus)

    # ── Layer Transition Rules ─────────────────────────────────────────────

    @staticmethod
    def should_promote(node: Node) -> bool:
        """Determine if a node should be promoted to a deeper layer."""
        if node.layer == MemoryLayer.ARCHIVE:
            return False
        promotion_thresholds: dict[str, tuple[float, int]] = {
            "working": (0.7, 3),     # importance ≥ 0.7 AND access_count ≥ 3
            "episodic": (0.6, 5),    # importance ≥ 0.6 AND access_count ≥ 5
            "semantic": (0.5, 10),   # importance ≥ 0.5 AND access_count ≥ 10
            "procedural": (0.7, 20), # importance ≥ 0.7 AND access_count ≥ 20
        }
        threshold = promotion_thresholds.get(node.layer.value)
        if threshold is None:
            return False
        return node.importance >= threshold[0] and node.access_count >= threshold[1]

    @staticmethod
    def next_layer(current: MemoryLayer) -> MemoryLayer | None:
        """Get the next deeper layer for promotion."""
        progression = {
            MemoryLayer.WORKING: MemoryLayer.EPISODIC,
            MemoryLayer.EPISODIC: MemoryLayer.SEMANTIC,
            MemoryLayer.SEMANTIC: MemoryLayer.PROCEDURAL,
            MemoryLayer.PROCEDURAL: MemoryLayer.ARCHIVE,
        }
        return progression.get(current)

    # ── Cognitive Sleep Cycle ──────────────────────────────────────────────

    def should_sleep(self, interval_hours: float = 6.0) -> bool:
        """Check if enough time has passed for a sleep cycle."""
        return (time.time() - self._last_sleep) >= (interval_hours * 3600)

    def execute_sleep_cycle(self, nodes: list[Node]) -> dict[str, Any]:
        """Execute the Cognitive Sleep Cycle: Integrate → Decay → Synthesize.

        Args:
            nodes: All nodes currently in the store.

        Returns:
            Report of actions taken during the cycle.
        """
        self._sleep_count += 1
        self._last_sleep = time.time()
        report: dict[str, Any] = {
            "cycle": self._sleep_count,
            "timestamp": self._last_sleep,
            "integrated": 0,
            "decayed": 0,
            "synthesized": 0,
            "promoted": 0,
            "demoted": 0,
        }

        # Phase 1: Integrate — check for new working memories that need embedding
        for node in nodes:
            if node.layer == MemoryLayer.WORKING and node.access_count == 0:
                report["integrated"] += 1

        # Phase 2: Decay — compute effective weights, identify low-retention nodes
        decayed_ids: list[str] = []
        for node in nodes:
            weight = self.effective_weight(node)
            if weight < 0.1:
                decayed_ids.append(node.hex_id)
                report["decayed"] += 1
            elif weight < 0.3:
                report["demoted"] += 1

        # Phase 3: Synthesize — identify promotion candidates
        for node in nodes:
            if self.should_promote(node):
                report["promoted"] += 1

        # Reset consecutive_hits for nodes with very old access
        for node in nodes:
            if node.age_days > 30 and node.consecutive_hits > 0:
                node.consecutive_hits = max(0, node.consecutive_hits - 1)
                report["synthesized"] += 1

        logger.info(
            f"Sleep cycle #{self._sleep_count}: "
            f"integrated={report['integrated']}, decayed={report['decayed']}, "
            f"promoted={report['promoted']}, demoted={report['demoted']}"
        )
        return report

    # ── Batch Computation ──────────────────────────────────────────────────

    def compute_all_retentions(self, nodes: list[Node]) -> dict[str, float]:
        """Compute retention scores for all nodes."""
        return {node.hex_id: node.retention for node in nodes}

    def find_decay_candidates(self, nodes: list[Node], threshold: float = 0.1) -> list[Node]:
        """Find nodes below retention threshold (candidates for archiving/demotion)."""
        return [node for node in nodes if node.retention < threshold]

    def find_promotion_candidates(self, nodes: list[Node]) -> list[Node]:
        """Find nodes eligible for layer promotion."""
        return [node for node in nodes if self.should_promote(node)]

    # ── Statistics ─────────────────────────────────────────────────────────

    def layer_stats(self, nodes: list[Node]) -> dict[str, dict[str, float]]:
        """Compute retention statistics per layer."""
        stats: dict[str, dict[str, float]] = {}
        for layer in MemoryLayer:
            layer_nodes = [n for n in nodes if n.layer == layer]
            if not layer_nodes:
                stats[layer.value] = {"count": 0, "avg_retention": 0.0, "avg_importance": 0.0}
                continue
            retentions = [n.retention for n in layer_nodes]
            importances = [n.importance for n in layer_nodes]
            stats[layer.value] = {
                "count": len(layer_nodes),
                "avg_retention": sum(retentions) / len(retentions),
                "avg_importance": sum(importances) / len(importances),
                "min_retention": min(retentions),
                "max_retention": max(retentions),
            }
        return stats
