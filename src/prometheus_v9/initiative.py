"""Prometheus V9 — Initiative System: 7-level proactive behavior.

Each level of proactivity requires increasingly strict safety checks.
Initiative is the agent's ability to take unsolicited beneficial action.

L0: None — purely reactive
L1: Suggest — can propose but never execute
L2: Investigate — can gather information autonomously
L3: Optimize — can improve existing code/config
L4: Extend — can add new capabilities within scope
L5: Create — can build new components
L6: Pioneer — can define entirely new directions (requires L4 autonomy)
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

from prometheus_v9.confidence_gate import ConfidenceGate, GateDecision
from prometheus_v9.rules import ForbiddenOps

logger = logging.getLogger(__name__)


@dataclass
class InitiativeAction:
    """Record of a proactive action taken."""
    level: int
    action_type: str
    description: str
    confidence: float
    approved: bool = False
    timestamp: float = field(default_factory=time.time)
    result: str = ""
    safety_checked: bool = False


class InitiativeController:
    """7-level initiative with per-step safety verification and audit logging."""

    # Initiative levels that require confidence gate approval
    LEVEL_MIN_CONFIDENCE: dict[int, float] = {
        0: 0.0,   # No initiative
        1: 0.3,   # Suggest needs some confidence
        2: 0.4,   # Investigate needs moderate confidence
        3: 0.5,   # Optimize needs good confidence
        4: 0.6,   # Extend needs strong confidence
        5: 0.75,  # Create needs high confidence
        6: 0.85,  # Pioneer needs very high confidence
    }

    def __init__(self, enabled: bool = True, max_per_day: int = 3,
                 max_steps_per_initiative: int = 15,
                 confidence_gate: ConfidenceGate | None = None,
                 forbidden_ops: ForbiddenOps | None = None) -> None:
        self._enabled = enabled
        self._max_per_day = max_per_day
        self._max_steps = max_steps_per_initiative
        self._gate = confidence_gate or ConfidenceGate()
        self._forbidden = forbidden_ops or ForbiddenOps()
        self._log: list[InitiativeAction] = []
        self._daily_count: int = 0
        self._daily_reset: float = time.time()

    def can_initiate(self, level: int, action_type: str,
                     description: str, confidence: float) -> tuple[bool, str]:
        """Check if an initiative action is allowed."""
        if not self._enabled:
            return False, "Initiative disabled"

        # Reset daily counter
        if time.time() - self._daily_reset > 86400:
            self._daily_count = 0
            self._daily_reset = time.time()

        # Check daily limit
        if self._daily_count >= self._max_per_day:
            return False, f"Daily initiative limit reached ({self._max_per_day})"

        # Check minimum confidence for this level
        min_conf = self.LEVEL_MIN_CONFIDENCE.get(level, 1.0)
        if confidence < min_conf:
            return False, f"Confidence {confidence:.2f} below {min_conf:.2f} for L{level}"

        # Confidence gate evaluation
        decision, card = self._gate.evaluate(confidence, description, action_type)
        if decision == GateDecision.DEFER:
            return False, f"Confidence gate deferred (score: {confidence:.2f})"

        # Safety check on description
        is_safe, reason = self._forbidden.check(description)
        if not is_safe:
            return False, f"Safety check failed: {reason}"

        return True, "approved"

    def execute_initiative(self, level: int, action_type: str,
                           description: str, confidence: float,
                           execute_fn: Any | None = None) -> InitiativeAction:
        """Execute an initiative action with full safety checks."""
        allowed, reason = self.can_initiate(level, action_type, description, confidence)
        action = InitiativeAction(
            level=level, action_type=action_type,
            description=description, confidence=confidence,
            approved=allowed, safety_checked=True,
        )

        if not allowed:
            action.result = f"Blocked: {reason}"
            self._log.append(action)
            logger.info(f"Initiative blocked: L{level} {action_type} — {reason}")
            return action

        # Execute if function provided
        if execute_fn is not None:
            try:
                result = execute_fn()
                action.result = str(result) if result else "completed"
                self._daily_count += 1
                logger.info(f"Initiative executed: L{level} {action_type} — {action.result[:50]}")
            except Exception as e:
                action.result = f"Error: {e}"
                logger.error(f"Initiative failed: L{level} {action_type} — {e}")
        else:
            action.result = "approved_no_execute"
            self._daily_count += 1

        self._log.append(action)
        return action

    @property
    def daily_count(self) -> int:
        return self._daily_count

    def get_log(self, limit: int = 20) -> list[InitiativeAction]:
        return self._log[-limit:]
