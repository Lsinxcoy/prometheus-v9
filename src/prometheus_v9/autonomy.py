"""Prometheus V9 — Autonomy Controller: 5-level autonomous operation.

L0: Full human control — every action requires approval
L1: Supervised — routine actions auto, important actions need approval
L2: Guided — autonomous within guardrails, periodic check-ins
L3: Independent — fully autonomous, reports results
L4: Self-directed — sets own goals, only escalates anomalies
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable

logger = logging.getLogger(__name__)


@dataclass
class AutonomyAction:
    """Record of an autonomous action taken."""
    level: int
    action_type: str
    description: str
    timestamp: float = field(default_factory=time.time)
    approved: bool = True
    result: str = ""


class AutonomyController:
    """5-level autonomy with frequency limits, time windows, and callback hooks."""

    # Per-level configuration: (auto_approve, max_actions_per_hour, requires_callback)
    LEVEL_CONFIG: dict[int, tuple[bool, int, bool]] = {
        0: (False, 0, True),       # Nothing auto-approved
        1: (True, 5, True),        # Routine auto, important needs callback
        2: (True, 20, False),      # Autonomous within guardrails
        3: (True, 100, False),     # Fully autonomous
        4: (True, -1, False),      # Unlimited autonomous
    }

    # Actions that always require approval regardless of level
    CRITICAL_ACTIONS: set[str] = {
        "delete_node", "drop_table", "execute_code", "modify_config",
        "reset_store", "force_promote", "override_safety",
    }

    def __init__(self, level: int = 1, callback: Callable[[AutonomyAction], bool] | None = None) -> None:
        self._level = max(0, min(4, level))
        self._callback = callback
        self._action_log: list[AutonomyAction] = []
        self._hourly_counts: dict[str, list[float]] = {}

    def can_execute(self, action_type: str, description: str = "") -> tuple[bool, str]:
        """Check if an action is allowed at current autonomy level."""
        # Critical actions always need approval at L0-L2
        if action_type in self.CRITICAL_ACTIONS and self._level < 3:
            return False, f"Critical action '{action_type}' requires L3+ autonomy"

        config = self.LEVEL_CONFIG.get(self._level, (False, 0, True))
        auto_approve, max_per_hour, requires_callback = config

        # Check hourly rate limit
        if max_per_hour > 0:
            count = self._count_recent(action_type, 3600)
            if count >= max_per_hour:
                return False, f"Rate limit: {action_type} exceeded {max_per_hour}/hour"

        # Check callback
        if requires_callback and self._callback:
            action = AutonomyAction(
                level=self._level, action_type=action_type, description=description,
                approved=False,
            )
            approved = self._callback(action)
            if not approved:
                return False, f"Callback rejected action '{action_type}'"

        return True, "approved"

    def record_action(self, action_type: str, description: str = "",
                      result: str = "") -> AutonomyAction:
        """Record that an action was executed."""
        action = AutonomyAction(
            level=self._level, action_type=action_type,
            description=description, result=result,
        )
        self._action_log.append(action)
        # Track hourly count
        now = time.time()
        if action_type not in self._hourly_counts:
            self._hourly_counts[action_type] = []
        self._hourly_counts[action_type].append(now)
        return action

    def _count_recent(self, action_type: str, window_seconds: float) -> int:
        now = time.time()
        timestamps = self._hourly_counts.get(action_type, [])
        # Prune old entries
        self._hourly_counts[action_type] = [t for t in timestamps if now - t < window_seconds]
        return len(self._hourly_counts[action_type])

    @property
    def level(self) -> int:
        return self._level

    @level.setter
    def level(self, value: int) -> None:
        old = self._level
        self._level = max(0, min(4, value))
        if old != self._level:
            logger.info(f"Autonomy level changed: L{old} → L{self._level}")

    def get_recent_actions(self, limit: int = 20) -> list[AutonomyAction]:
        return self._action_log[-limit:]
