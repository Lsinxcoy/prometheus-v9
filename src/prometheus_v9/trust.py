"""Prometheus V9 — Trust System: PENDING → HIGH_SIGNAL → VERIFIED.

Three-level trust with stale trust degradation.
Trust is earned through cross-validation, not assumed.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from prometheus_v9.schema import Node, TrustLevel

logger = logging.getLogger(__name__)


class TrustManager:
    """Three-level trust management with stale trust degradation."""

    # Trust promotion rules:
    # PENDING → HIGH_SIGNAL: 2+ independent sources agree
    # HIGH_SIGNAL → VERIFIED: Actually used and proven effective
    # Any level → PENDING: Contradictory evidence found

    STALE_DAYS: dict[TrustLevel, float] = {
        TrustLevel.PENDING: 30.0,
        TrustLevel.HIGH_SIGNAL: 90.0,
        TrustLevel.VERIFIED: 365.0,
    }

    def __init__(self) -> None:
        self._validation_log: list[dict[str, Any]] = []

    def evaluate_trust(self, node: Node, cross_sources: list[Node] | None = None) -> TrustLevel:
        """Evaluate trust level for a node based on cross-validation evidence."""
        current = node.trust_level

        # Already verified — stay unless contradicted
        if current == TrustLevel.VERIFIED:
            return TrustLevel.VERIFIED

        # Check cross-validation
        if cross_sources is None:
            cross_sources = []

        # Count independent supporting sources
        supporting = [s for s in cross_sources
                      if s.id != node.id and self._content_agrees(node.content, s.content)]
        contradicting = [s for s in cross_sources
                         if s.id != node.id and self._content_contradicts(node.content, s.content)]

        # Contradictory evidence degrades trust
        if contradicting:
            self._log_validation(node, "degraded", f"{len(contradicting)} contradicting sources")
            return TrustLevel.PENDING

        # Promotion rules
        if current == TrustLevel.PENDING and len(supporting) >= 2:
            self._log_validation(node, "promoted", "2+ supporting sources")
            return TrustLevel.HIGH_SIGNAL

        if current == TrustLevel.HIGH_SIGNAL and node.access_count >= 5 and node.provenance.confidence >= 0.7:
            self._log_validation(node, "promoted", f"used {node.access_count} times, provenance confidence {node.provenance.confidence:.2f}")
            return TrustLevel.VERIFIED

        return current

    def check_stale(self, node: Node) -> bool:
        """Check if a node's trust should be degraded due to staleness."""
        stale_days = self.STALE_DAYS.get(node.trust_level, 30.0)
        age_days = node.age_days
        days_since_access = (time.time() - node.updated_at) / 86400.0 if node.updated_at > 0 else age_days

        if days_since_access > stale_days and node.trust_level != TrustLevel.PENDING:
            logger.info(f"Node {node.hex_id[:8]} trust stale: {days_since_access:.0f} days since access")
            return True
        return False

    def _content_agrees(self, content_a: str, content_b: str) -> bool:
        """Check if two content strings agree (simple word overlap)."""
        if not content_a or not content_b:
            return False
        words_a = set(content_a.lower().split())
        words_b = set(content_b.lower().split())
        if not words_a or not words_b:
            return False
        overlap = len(words_a & words_b) / min(len(words_a), len(words_b))
        return overlap > 0.6

    def _content_contradicts(self, content_a: str, content_b: str) -> bool:
        """Check if two content strings contradict (has negation mismatch)."""
        a_neg = any(w in content_a.lower() for w in ["not ", "never ", "no ", "don't ", "isn't "])
        b_neg = any(w in content_b.lower() for w in ["not ", "never ", "no ", "don't ", "isn't "])
        # One negated, the other not — likely contradiction
        if a_neg != b_neg and self._content_agrees(content_a.replace("not ", ""), content_b):
            return True
        return False

    def _log_validation(self, node: Node, action: str, reason: str) -> None:
        self._validation_log.append({
            "node_id": node.hex_id[:8],
            "action": action,
            "reason": reason,
            "timestamp": time.time(),
        })

    def get_validation_log(self, limit: int = 20) -> list[dict[str, Any]]:
        return self._validation_log[-limit:]
