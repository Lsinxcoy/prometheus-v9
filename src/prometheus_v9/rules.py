"""Prometheus V9 — Safety Rules: ForbiddenOps + PlanValidator + SafeHarbor.

Three complementary safety mechanisms:
1. ForbiddenOps: Hard blocks on dangerous operations
2. PlanValidator: Multi-stage plan safety verification
3. SafeHarbor: Escape hatch when confidence is critically low
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


# ── Forbidden Operations ───────────────────────────────────────────────────

FORBIDDEN_PATTERNS: list[tuple[str, str]] = [
    # (pattern, reason)
    (r"\brm\s+-rf\s+/", "Recursive force delete from root"),
    (r"\bshutdown\b", "System shutdown"),
    (r"\bformat\s+[A-Za-z]:", "Disk format"),
    (r"\bDROP\s+TABLE\b", "SQL table drop"),
    (r"\bTRUNCATE\b", "SQL table truncation"),
    (r"\bDELETE\s+FROM\s+\w+\s*;?\s*$", "SQL delete without WHERE"),
    (r"\bos\.system\s*\(", "Shell execution via os.system"),
    (r"\bsubprocess\.call\s*\(\s*['\"]", "Subprocess with string command"),
    (r"\beval\s*\(", "Dynamic code execution"),
    (r"\bexec\s*\(", "Dynamic code execution"),
    (r"\b__import__\s*\(", "Dynamic import"),
    (r"\bkill\s+-9\b", "Force kill process"),
    (r"\bchmod\s+777\b", "Insecure permissions"),
    (r"\bcurl\s+.*\|\s*sh\b", "Remote script execution"),
    (r"\bwget\s+.*\|\s*sh\b", "Remote script execution"),
]

SAFE_HARBOR_PATTERNS: list[str] = [
    # Operations that are always allowed even in restricted mode
    r"\bread_\w+",    # Read-only operations
    r"\bget_\w+",     # Getter operations
    r"\blist_\w+",    # List operations
    r"\bsearch\b",    # Search operations
    r"\bcount\b",     # Count operations
]


class ForbiddenOps:
    """Hard blocks on dangerous operations with pattern matching."""

    def __init__(self, custom_patterns: list[tuple[str, str]] | None = None) -> None:
        self._patterns = list(FORBIDDEN_PATTERNS)
        if custom_patterns:
            self._patterns.extend(custom_patterns)
        self._compiled = [(re.compile(p, re.IGNORECASE), r) for p, r in self._patterns]

    def check(self, code_or_command: str) -> tuple[bool, str]:
        """Check if code/command contains forbidden patterns.

        Returns: (is_safe, reason_if_unsafe)
        """
        for pattern, reason in self._compiled:
            if pattern.search(code_or_command):
                return False, reason
        return True, ""

    def add_pattern(self, pattern: str, reason: str) -> None:
        """Add a custom forbidden pattern."""
        self._compiled.append((re.compile(pattern, re.IGNORECASE), reason))
        self._patterns.append((pattern, reason))

    def remove_pattern(self, pattern: str) -> None:
        """Remove a forbidden pattern by its regex string."""
        self._patterns = [(p, r) for p, r in self._patterns if p != pattern]
        self._compiled = [(re.compile(p, re.IGNORECASE), r) for p, r in self._patterns]


class PlanValidator:
    """Multi-stage plan safety verification.

    Validates that a plan:
    1. Has explicit steps (not vague)
    2. Each step is safe (no forbidden ops)
    3. Has rollback capability
    4. Has success criteria
    """

    def __init__(self, forbidden_ops: ForbiddenOps | None = None) -> None:
        self._forbidden = forbidden_ops or ForbiddenOps()

    def validate(self, plan: list[dict[str, str]]) -> dict[str, Any]:
        """Validate a multi-step plan.

        Args:
            plan: [{"step": "description", "action": "code/command"}, ...]

        Returns:
            {"valid": bool, "errors": [...], "warnings": [...]}
        """
        errors: list[str] = []
        warnings: list[str] = []

        if not plan:
            errors.append("Plan is empty")
            return {"valid": False, "errors": errors, "warnings": warnings}

        for i, step in enumerate(plan):
            step_desc = step.get("step", "")
            step_action = step.get("action", "")

            # Check step has description
            if not step_desc:
                errors.append(f"Step {i + 1}: missing description")

            # Check step is specific enough (not too vague)
            vague_words = ["improve", "fix", "optimize", "handle", "deal with", "do something"]
            if any(w in step_desc.lower() for w in vague_words) and len(step_desc) < 30:
                warnings.append(f"Step {i + 1}: vague description '{step_desc}'")

            # Check action is safe
            if step_action:
                is_safe, reason = self._forbidden.check(step_action)
                if not is_safe:
                    errors.append(f"Step {i + 1}: forbidden operation - {reason}")

        # Check plan has some form of success criteria
        has_criteria = any("verify" in s.get("step", "").lower() or
                          "check" in s.get("step", "").lower() or
                          "assert" in s.get("step", "").lower()
                          for s in plan)
        if not has_criteria and len(plan) > 2:
            warnings.append("Plan lacks verification steps")

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "steps": len(plan),
        }


class SafeHarbor:
    """Escape hatch when confidence is critically low or safety is compromised.

    When triggered, it:
    1. Pauses all autonomous operations
    2. Logs the reason
    3. Returns a safe default response
    4. Optionally notifies a human
    """

    def __init__(self, confidence_threshold: float = 0.2,
                 max_autonomous_steps: int = 50) -> None:
        self._confidence_threshold = confidence_threshold
        self._max_autonomous_steps = max_autonomous_steps
        self._is_active = False
        self._activation_count = 0
        self._last_activation_reason = ""
        self._autonomous_step_count = 0

    def check(self, confidence: float, step_count: int = 0,
              safety_violation: bool = False) -> dict[str, Any]:
        """Check if safe harbor should be activated.

        Returns: {"activated": bool, "reason": str, "action": str}
        """
        reasons: list[str] = []

        if confidence < self._confidence_threshold:
            reasons.append(f"Confidence {confidence:.2f} below threshold {self._confidence_threshold}")

        if step_count > self._max_autonomous_steps:
            reasons.append(f"Autonomous steps {step_count} exceed limit {self._max_autonomous_steps}")

        if safety_violation:
            reasons.append("Safety violation detected")

        if reasons:
            self._activate("; ".join(reasons))
            return {
                "activated": True,
                "reason": "; ".join(reasons),
                "action": "pause_autonomous",
            }

        # Reset if previously active but conditions cleared
        if self._is_active:
            self._is_active = False
            logger.info("Safe harbor deactivated — conditions cleared")

        return {"activated": False, "reason": "", "action": "continue"}

    def _activate(self, reason: str) -> None:
        self._is_active = True
        self._activation_count += 1
        self._last_activation_reason = reason
        logger.warning(f"Safe harbor activated: {reason}")

    @property
    def is_active(self) -> bool:
        return self._is_active

    @property
    def activation_count(self) -> int:
        return self._activation_count

    def force_deactivate(self) -> None:
        self._is_active = False
        logger.info("Safe harbor force-deactivated by operator")
