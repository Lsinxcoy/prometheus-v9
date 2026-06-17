"""Tests for L3 Safety: breaker, gate, validator, manager."""
from prometheus_v9.breaker import PerToolCircuitBreaker, BreakerState, BreakerConfig
from prometheus_v9.gate import ConfidenceGate, GateDecision
from prometheus_v9.validator import ChainValidator
from prometheus_v9.manager import SafetyManager


class TestBreaker:
    def test_initial_state_closed(self):
        cb = PerToolCircuitBreaker()
        assert cb.get_state("tool1") == BreakerState.CLOSED

    def test_opens_after_failures(self):
        cb = PerToolCircuitBreaker(BreakerConfig(failure_threshold=3))
        for _ in range(3):
            cb.record_failure("tool1")
        assert cb.get_state("tool1") == BreakerState.OPEN

    def test_blocks_when_open(self):
        cb = PerToolCircuitBreaker(BreakerConfig(failure_threshold=2, recovery_timeout=9999))
        cb.record_failure("tool1")
        cb.record_failure("tool1")
        assert not cb.can_execute("tool1")

    def test_per_tool_independence(self):
        cb = PerToolCircuitBreaker(BreakerConfig(failure_threshold=2))
        cb.record_failure("tool1")
        cb.record_failure("tool1")
        assert cb.get_state("tool1") == BreakerState.OPEN
        assert cb.get_state("tool2") == BreakerState.CLOSED


class TestGate:
    def test_high_confidence_proceed(self):
        gate = ConfidenceGate()
        result = gate.evaluate("safe content", "code", 0.9)
        assert result.decision == GateDecision.PROCEED

    def test_low_confidence_defer(self):
        gate = ConfidenceGate()
        result = gate.evaluate("risky content", "code", 0.3)
        assert result.decision == GateDecision.DEFER

    def test_oep_detection(self):
        """OEP: contradictory content flagged as suspect."""
        gate = ConfidenceGate()
        result = gate.evaluate("This is good and should always be done", "code", 0.8, existing_knowledge=["This is bad and should never be done"])
        assert result.oep_suspect


class TestValidator:
    def test_valid_code(self):
        v = ChainValidator()
        result = v.validate("def foo():\n    return 42\n")
        assert result.valid
        assert result.dimensions["syntax"] == 1.0

    def test_invalid_syntax(self):
        v = ChainValidator()
        result = v.validate("def foo(  ")
        assert not result.valid
        assert result.dimensions["syntax"] == 0.0

    def test_dangerous_patterns(self):
        v = ChainValidator()
        result = v.validate("import os\nos.system('rm -rf /')\n")
        assert not result.valid or result.dimensions["safety"] < 0.5

    def test_attack_chain_detection(self):
        v = ChainValidator()
        result = v.validate("import os\nos.system('cmd')\nsubprocess.call(['rm'])\n")
        assert result.attack_chain_detected


class TestSafetyManager:
    def test_full_check_pass(self):
        sm = SafetyManager()
        result = sm.check("safe_tool", "def foo(): pass", confidence=0.9)
        assert result["allowed"]

    def test_full_check_blocked_by_breaker(self):
        sm = SafetyManager()
        # Trip the breaker
        for _ in range(5):
            sm._breaker.record_failure("broken_tool")
        result = sm.check("broken_tool", "def foo(): pass", confidence=0.9)
        assert not result["allowed"]

    def test_audit_hash_changes(self):
        sm = SafetyManager()
        sm.check("tool", "code1")
        h1 = sm.audit_hash
        sm.check("tool", "code2")
        h2 = sm.audit_hash
        assert h1 != h2
