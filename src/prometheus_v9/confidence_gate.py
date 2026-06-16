"""Prometheus V9 — Confidence Gate with Improvement Cards.

Three-gate model: PROCEED / ASK / DEFER
+ ImprovementCard for tracking and resolving low-confidence decisions.
Based on CISC paper: confidence-weighted decision making.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class GateDecision(str, Enum):
    PROCEED = "proceed"  # Confidence ≥ 0.7: execute autonomously
    ASK = "ask"          # 0.3 ≤ Confidence < 0.7: ask for confirmation
    DEFER = "defer"      # Confidence < 0.3: escalate to human


@dataclass
class ImprovementCard:
    """Tracks a low-confidence decision for later review and improvement."""
    id: str = ""
    decision: str = ""
    confidence: float = 0.0
    context: str = ""
    suggested_improvement: str = ""
    status: str = "open"  # open / resolved / dismissed
    created_at: float = field(default_factory=time.time)
    resolved_at: float = 0.0
    resolution: str = ""

    def resolve(self, resolution: str) -> None:
        self.status = "resolved"
        self.resolution = resolution
        self.resolved_at = time.time()

    def dismiss(self) -> None:
        self.status = "dismissed"
        self.resolved_at = time.time()


class ConfidenceGate:
    """Three-gate confidence evaluator with improvement card tracking."""

    def __init__(self, proceed_threshold: float = 0.7, defer_threshold: float = 0.3,
                 max_open_cards: int = 100) -> None:
        self._proceed_threshold = proceed_threshold
        self._defer_threshold = defer_threshold
        self._max_open_cards = max_open_cards
        self._cards: list[ImprovementCard] = []
        self._card_counter: int = 0

    # ── Main Gate ──────────────────────────────────────────────────────────

    def evaluate(self, confidence: float, context: str = "",
                 decision: str = "") -> tuple[GateDecision, ImprovementCard | None]:
        """Evaluate confidence and return gate decision + optional improvement card.

        Args:
            confidence: Computed confidence score (0-1).
            context: Description of the situation.
            decision: The proposed action.

        Returns:
            (GateDecision, Optional[ImprovementCard])
        """
        if confidence >= self._proceed_threshold:
            return GateDecision.PROCEED, None

        # Create improvement card for non-PROCEED decisions
        self._card_counter += 1
        card = ImprovementCard(
            id=f"card_{self._card_counter:04d}",
            decision=decision or f"action_at_conf_{confidence:.2f}",
            confidence=confidence,
            context=context,
            suggested_improvement=self._suggest_improvement(confidence, context),
        )
        self._cards.append(card)

        # Evict oldest open cards if over limit
        open_cards = [c for c in self._cards if c.status == "open"]
        while len(open_cards) > self._max_open_cards:
            oldest = next((c for c in self._cards if c.status == "open"), None)
            if oldest:
                oldest.dismiss()
                open_cards.remove(oldest)
            else:
                break

        if confidence >= self._defer_threshold:
            return GateDecision.ASK, card
        else:
            return GateDecision.DEFER, card

    def evaluate_with_weight(self, scores: list[tuple[float, float]],
                              context: str = "") -> tuple[GateDecision, float, ImprovementCard | None]:
        """Confidence-weighted evaluation (CISC pattern).

        Args:
            scores: [(confidence, weight), ...] from multiple sources.
            context: Decision context.

        Returns:
            (GateDecision, weighted_confidence, Optional[ImprovementCard])
        """
        if not scores:
            return GateDecision.DEFER, 0.0, None

        total_weight = sum(w for _, w in scores)
        if total_weight < 1e-8:
            return GateDecision.DEFER, 0.0, None

        weighted_confidence = sum(c * w for c, w in scores) / total_weight
        decision, card = self.evaluate(weighted_confidence, context)
        return decision, weighted_confidence, card

    # ── Improvement Suggestions ────────────────────────────────────────────

    def _suggest_improvement(self, confidence: float, context: str) -> str:
        """Generate a heuristic improvement suggestion based on confidence level."""
        if confidence < 0.1:
            return "Insufficient information. Gather more data before deciding."
        elif confidence < 0.3:
            return "Very low confidence. Consider consulting a domain expert."
        elif confidence < 0.5:
            return "Moderate uncertainty. Cross-validate with additional sources."
        elif confidence < 0.7:
            return "Close to threshold. A single additional validation may suffice."
        return "Near proceed threshold. Minor additional evidence needed."

    # ── Card Management ────────────────────────────────────────────────────

    def get_open_cards(self) -> list[ImprovementCard]:
        return [c for c in self._cards if c.status == "open"]

    def get_card(self, card_id: str) -> ImprovementCard | None:
        return next((c for c in self._cards if c.id == card_id), None)

    def resolve_card(self, card_id: str, resolution: str) -> bool:
        card = self.get_card(card_id)
        if card:
            card.resolve(resolution)
            return True
        return False

    def dismiss_card(self, card_id: str) -> bool:
        card = self.get_card(card_id)
        if card:
            card.dismiss()
            return True
        return False

    # ── Statistics ─────────────────────────────────────────────────────────

    def stats(self) -> dict[str, Any]:
        open_count = sum(1 for c in self._cards if c.status == "open")
        resolved_count = sum(1 for c in self._cards if c.status == "resolved")
        dismissed_count = sum(1 for c in self._cards if c.status == "dismissed")
        avg_confidence = 0.0
        open_cards = [c for c in self._cards if c.status == "open"]
        if open_cards:
            avg_confidence = sum(c.confidence for c in open_cards) / len(open_cards)
        return {
            "total_cards": len(self._cards),
            "open": open_count,
            "resolved": resolved_count,
            "dismissed": dismissed_count,
            "avg_open_confidence": round(avg_confidence, 3),
        }
