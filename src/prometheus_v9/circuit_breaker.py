"""Prometheus V9 — Circuit Breaker with Per-Tool/Per-Provider isolation.

Three-state model: Closed → Open → Half-Open
Based on AppScale 2026 production patterns:
- Per-Tool isolation: one tool's failure doesn't affect others
- Per-Provider isolation: one LLM provider's outage doesn't affect others
- Delay + Cost triggers in addition to failure triggers
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class BreakerState(str, Enum):
    CLOSED = "closed"        # Normal: requests pass through
    OPEN = "open"            # Tripped: requests rejected immediately
    HALF_OPEN = "half_open"  # Probing: allow one test request


@dataclass
class BreakerMetrics:
    """Metrics tracked per breaker instance."""
    failure_count: int = 0
    success_count: int = 0
    timeout_count: int = 0
    cost_overrun_count: int = 0
    last_failure_time: float = 0.0
    last_success_time: float = 0.0
    total_latency_ms: float = 0.0
    request_count: int = 0


class CircuitBreaker:
    """Per-Tool/Per-Provider circuit breaker with delay and cost triggers."""

    def __init__(self, failure_threshold: int = 5, timeout_seconds: int = 60,
                 half_open_max_calls: int = 3, latency_threshold_ms: float = 30000.0,
                 cost_threshold: float = 10.0) -> None:
        self._failure_threshold = failure_threshold
        self._timeout_seconds = timeout_seconds
        self._half_open_max_calls = half_open_max_calls
        self._latency_threshold_ms = latency_threshold_ms
        self._cost_threshold = cost_threshold
        self._breakers: dict[str, tuple[BreakerState, BreakerMetrics]] = {}
        self._lock = threading.RLock()

    def _get_breaker(self, name: str) -> tuple[BreakerState, BreakerMetrics]:
        if name not in self._breakers:
            self._breakers[name] = (BreakerState.CLOSED, BreakerMetrics())
        return self._breakers[name]

    # ── Request Flow ───────────────────────────────────────────────────────

    def allow_request(self, name: str) -> bool:
        """Check if a request should be allowed through."""
        with self._lock:
            state, metrics = self._get_breaker(name)

            if state == BreakerState.CLOSED:
                return True

            if state == BreakerState.OPEN:
                # Check if timeout has elapsed → transition to half-open
                elapsed = time.time() - metrics.last_failure_time
                if elapsed >= self._timeout_seconds:
                    self._breakers[name] = (BreakerState.HALF_OPEN, metrics)
                    logger.info(f"Circuit breaker [{name}]: OPEN → HALF_OPEN (timeout elapsed)")
                    return True
                return False

            if state == BreakerState.HALF_OPEN:
                # Allow limited test requests
                if metrics.request_count < self._half_open_max_calls:
                    return True
                return False

            return False

    def record_success(self, name: str, latency_ms: float = 0.0, cost: float = 0.0) -> None:
        """Record a successful request."""
        with self._lock:
            state, metrics = self._get_breaker(name)
            metrics.success_count += 1
            metrics.request_count += 1
            metrics.last_success_time = time.time()
            metrics.total_latency_ms += latency_ms

            # Check cost trigger
            if cost > self._cost_threshold:
                metrics.cost_overrun_count += 1
                if metrics.cost_overrun_count >= self._failure_threshold:
                    self._trip(name, metrics, "cost_overrun")
                    return

            if state == BreakerState.HALF_OPEN:
                # Successful probe → close the circuit
                self._breakers[name] = (BreakerState.CLOSED, metrics)
                logger.info(f"Circuit breaker [{name}]: HALF_OPEN → CLOSED (probe succeeded)")

    def record_failure(self, name: str, latency_ms: float = 0.0) -> None:
        """Record a failed request."""
        with self._lock:
            state, metrics = self._get_breaker(name)
            metrics.failure_count += 1
            metrics.request_count += 1
            metrics.last_failure_time = time.time()
            metrics.total_latency_ms += latency_ms

            # Check latency trigger
            if latency_ms > self._latency_threshold_ms:
                metrics.timeout_count += 1

            if state == BreakerState.HALF_OPEN:
                # Failed probe → reopen
                self._trip(name, metrics, "probe_failed")
                return

            if state == BreakerState.CLOSED:
                if metrics.failure_count >= self._failure_threshold:
                    self._trip(name, metrics, "failure_threshold")
                elif metrics.timeout_count >= self._failure_threshold:
                    self._trip(name, metrics, "latency_threshold")

    # ── State Transitions ──────────────────────────────────────────────────

    def _trip(self, name: str, metrics: BreakerMetrics, reason: str) -> None:
        """Trip the breaker to OPEN state."""
        self._breakers[name] = (BreakerState.OPEN, metrics)
        logger.warning(f"Circuit breaker [{name}]: → OPEN (reason: {reason})")

    def reset(self, name: str) -> None:
        """Manually reset a breaker to CLOSED."""
        with self._lock:
            self._breakers[name] = (BreakerState.CLOSED, BreakerMetrics())
            logger.info(f"Circuit breaker [{name}]: manually reset to CLOSED")

    def reset_all(self) -> None:
        """Reset all breakers."""
        with self._lock:
            self._breakers.clear()
            logger.info("All circuit breakers reset")

    # ── Status ─────────────────────────────────────────────────────────────

    def get_state(self, name: str) -> BreakerState:
        state, _ = self._get_breaker(name)
        return state

    def get_metrics(self, name: str) -> BreakerMetrics:
        _, metrics = self._get_breaker(name)
        return metrics

    def get_all_states(self) -> dict[str, dict[str, Any]]:
        """Get states of all breakers."""
        result: dict[str, dict[str, Any]] = {}
        with self._lock:
            for name, (state, metrics) in self._breakers.items():
                result[name] = {
                    "state": state.value,
                    "failures": metrics.failure_count,
                    "successes": metrics.success_count,
                    "timeouts": metrics.timeout_count,
                    "cost_overruns": metrics.cost_overrun_count,
                }
        return result

    # ── Context Manager ────────────────────────────────────────────────────

    def protect(self, name: str):
        """Context manager for protected execution."""
        return _BreakerContext(self, name)


class _BreakerContext:
    """Context manager that wraps a call with circuit breaker protection."""

    def __init__(self, breaker: CircuitBreaker, name: str) -> None:
        self._breaker = breaker
        self._name = name
        self._start_time: float = 0.0

    def __enter__(self) -> _BreakerContext:
        if not self._breaker.allow_request(self._name):
            raise CircuitOpenError(f"Circuit breaker [{self._name}] is OPEN")
        self._start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:  # type: ignore
        latency_ms = (time.time() - self._start_time) * 1000
        if exc_type is not None:
            self._breaker.record_failure(self._name, latency_ms)
        else:
            self._breaker.record_success(self._name, latency_ms)
        return False  # Don't suppress exceptions


class CircuitOpenError(Exception):
    """Raised when a circuit breaker is open and rejects a request."""
    pass
