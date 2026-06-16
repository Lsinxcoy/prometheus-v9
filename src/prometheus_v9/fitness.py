"""Prometheus V9 — Three-stage Fitness Evaluation.

Stage 1: Static — Code quality metrics (no execution needed)
Stage 2: Dynamic — Runtime behavior metrics (requires execution)
Stage 3: LLM Judge — Semantic quality assessment (requires LLM call)

Each stage produces a 0-1 score. Composite = weighted average.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from prometheus_v9.schema import FitnessResult, Genome

logger = logging.getLogger(__name__)


class FitnessEvaluator:
    """Three-stage fitness evaluation with configurable weights."""

    def __init__(self, w_static: float = 0.3, w_dynamic: float = 0.3, w_llm: float = 0.4,
                 promote_threshold: float = 0.7) -> None:
        self._w_static = w_static
        self._w_dynamic = w_dynamic
        self._w_llm = w_llm
        self._promote_threshold = promote_threshold

    # ── Main Evaluation ────────────────────────────────────────────────────

    def evaluate(self, genome: Genome, execution_result: dict[str, Any] | None = None,
                 llm_feedback: str | None = None) -> FitnessResult:
        """Run three-stage evaluation on a genome."""
        static = self._static_eval(genome)
        dynamic = self._dynamic_eval(genome, execution_result)
        llm = self._llm_eval(genome, llm_feedback)

        composite = (self._w_static * static +
                     self._w_dynamic * dynamic +
                     self._w_llm * llm)

        can_promote = composite >= self._promote_threshold

        return FitnessResult(
            composite=composite,
            static_score=static,
            dynamic_score=dynamic,
            llm_score=llm,
            can_promote=can_promote,
            details={
                "genome_id": genome.id,
                "fingerprint": genome.fingerprint,
                "generation": genome.generation,
            },
        )

    def evaluate_batch(self, genomes: list[Genome],
                       execution_results: dict[str, dict] | None = None,
                       llm_feedbacks: dict[str, str] | None = None) -> dict[str, FitnessResult]:
        """Evaluate a batch of genomes."""
        results: dict[str, FitnessResult] = {}
        for genome in genomes:
            exec_res = (execution_results or {}).get(genome.id)
            llm_fb = (llm_feedbacks or {}).get(genome.id)
            results[genome.id] = self.evaluate(genome, exec_res, llm_fb)
        return results

    # ── Stage 1: Static Evaluation ─────────────────────────────────────────

    def _static_eval(self, genome: Genome) -> float:
        """Code quality metrics without execution.

        Checks: syntax validity, line count, complexity, docstrings, type hints.
        """
        if not genome.code:
            return 0.0

        score = 0.0
        code = genome.code
        lines = code.split("\n")
        non_empty = [l for l in lines if l.strip() and not l.strip().startswith("#")]

        # Syntax validity (weight: 0.3)
        try:
            compile(code, "<genome>", "exec")
            score += 0.3
        except SyntaxError:
            score += 0.0

        # Reasonable length (weight: 0.2) — 10-200 non-empty lines is ideal
        line_count = len(non_empty)
        if 10 <= line_count <= 200:
            score += 0.2
        elif line_count < 10:
            score += 0.1
        elif line_count <= 500:
            score += 0.1
        # else: 0

        # Function count (weight: 0.2) — at least 1 function
        func_count = len(re.findall(r"\bdef\s+\w+", code))
        if func_count >= 1:
            score += 0.2
        elif func_count == 0:
            score += 0.0

        # Docstrings (weight: 0.15) — at least 1 docstring
        docstrings = len(re.findall(r'""".*?"""', code, re.DOTALL))
        docstrings += len(re.findall(r"'''.*?'''", code, re.DOTALL))
        if docstrings >= 1:
            score += 0.15

        # Type hints (weight: 0.15) — at least some annotations
        type_hints = len(re.findall(r"->\s*\w+", code))
        type_hints += len(re.findall(r":\s*\w+\s*[=,)]", code))
        if type_hints >= 2:
            score += 0.15
        elif type_hints >= 1:
            score += 0.08

        return min(1.0, score)

    # ── Stage 2: Dynamic Evaluation ────────────────────────────────────────

    def _dynamic_eval(self, genome: Genome, execution_result: dict[str, Any] | None) -> float:
        """Runtime behavior metrics.

        If no execution_result provided, estimate from code structure.
        """
        if execution_result is None:
            # Estimate: code with try/except and return statements is likely more robust
            if not genome.code:
                return 0.0
            score = 0.3  # Base score for having code
            if "try:" in genome.code:
                score += 0.2
            if "return " in genome.code:
                score += 0.2
            if "raise " in genome.code:
                score += 0.1
            if "logging" in genome.code:
                score += 0.1
            if "assert " in genome.code:
                score += 0.1
            return min(1.0, score)

        # Use actual execution results
        score = 0.0
        # Did it run without errors?
        if execution_result.get("success", False):
            score += 0.4
        # Did it produce output?
        if execution_result.get("output"):
            score += 0.2
        # Execution time (faster is better, up to a point)
        exec_time = execution_result.get("time_seconds", 0)
        if 0 < exec_time < 1.0:
            score += 0.2
        elif 1.0 <= exec_time < 5.0:
            score += 0.1
        # Memory usage
        mem_mb = execution_result.get("memory_mb", 0)
        if 0 < mem_mb < 100:
            score += 0.2
        elif 100 <= mem_mb < 500:
            score += 0.1

        return min(1.0, score)

    # ── Stage 3: LLM Judge ─────────────────────────────────────────────────

    def _llm_eval(self, genome: Genome, llm_feedback: str | None) -> float:
        """Semantic quality assessment via LLM.

        If no LLM feedback provided, use heuristic estimation.
        In production, this calls the configured LLM with a judging prompt.
        """
        if llm_feedback is not None:
            # Parse LLM feedback for a score
            # Expected format: "Score: 0.8\nReason: ..."
            score_match = re.search(r"[Ss]core[:\s]+([0-9.]+)", llm_feedback)
            if score_match:
                return min(1.0, max(0.0, float(score_match.group(1))))
            # Fallback: count positive vs negative words
            positive = sum(1 for w in ["good", "excellent", "correct", "well", "proper"]
                          if w in llm_feedback.lower())
            negative = sum(1 for w in ["bad", "wrong", "error", "poor", "incorrect"]
                          if w in llm_feedback.lower())
            total = positive + negative
            if total > 0:
                return positive / total
            return 0.5

        # Heuristic estimation when no LLM available
        if not genome.code:
            return 0.0
        score = 0.3  # Base
        # Longer, more detailed code tends to be more complete
        if len(genome.code) > 100:
            score += 0.2
        # Has error handling
        if "except" in genome.code:
            score += 0.15
        # Has logging
        if "logger" in genome.code or "logging" in genome.code:
            score += 0.1
        # Has configuration
        if "config" in genome.code.lower():
            score += 0.1
        # Has tests
        if "test" in genome.code.lower() or "assert" in genome.code:
            score += 0.15

        return min(1.0, score)
