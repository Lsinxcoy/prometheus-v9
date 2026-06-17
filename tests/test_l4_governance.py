"""Tests for L4 Governance: autonomy, trust, initiative."""
from prometheus_v9.autonomy import AutonomyManager, AutonomyLevel, AutonomyDecision
from prometheus_v9.trust import TrustManager, MoatAssessment
from prometheus_v9.initiative import InitiativeLayer
from prometheus_v9.schema import TrustLevel


class TestAutonomy:
    def test_default_level(self):
        am = AutonomyManager()
        assert am.current_level == AutonomyLevel.L2_ASSIST

    def test_read_always_auto(self):
        am = AutonomyManager()
        d = am.decide("read")
        assert d.auto_execute

    def test_code_never_auto_t8(self):
        """T8: Code changes ALWAYS require approval."""
        am = AutonomyManager(default_level=AutonomyLevel.L4_FULL_AUTO)
        d = am.decide("write_code")
        assert not d.auto_execute
        assert d.requires_approval

    def test_level_gating(self):
        am = AutonomyManager(default_level=AutonomyLevel.L0_OBSERVE)
        d = am.decide("write_config")
        assert not d.auto_execute  # L0 can't do anything

    def test_budget_tracking(self):
        am = AutonomyManager(budget_tokens=100)
        am.consume_budget(tokens=80)
        budget = am.budget_remaining
        assert budget["tokens"] == 20


class TestTrust:
    def test_initial_trust(self):
        tm = TrustManager()
        assert tm.get_trust("new_entity").value == "pending"

    def test_upgrade_to_high_signal(self):
        tm = TrustManager()
        for _ in range(6):
            level = tm.record_outcome("entity1", True)
        assert level == TrustLevel.HIGH_SIGNAL or tm.get_trust("entity1") == TrustLevel.HIGH_SIGNAL

    def test_moat_assessment(self):
        tm = TrustManager()
        assessment = tm.moat_assess("well structured content with good data", "verified_source")
        assert 0 <= assessment.overall <= 1.0
        assert 0 <= assessment.data_layer <= 1.0

    def test_ssgm_consistency(self):
        tm = TrustManager()
        # Similar modification = consistent
        assert tm.ssgm_consistency_check("The system should process data", "The system must process data")
        # Completely different = inconsistent
        assert not tm.ssgm_consistency_check("Process data efficiently", "Delete all files immediately")

    def test_semantic_drift(self):
        tm = TrustManager()
        assert not tm.detect_semantic_drift("entity1", "initial content")
        # Same content = no drift
        assert not tm.detect_semantic_drift("entity1", "initial content")
        # Very different = drift
        assert tm.detect_semantic_drift("entity1", "completely different unrelated content xyz")


class TestInitiative:
    def test_safe_action_approved(self):
        il = InitiativeLayer()
        result = il.propose("read", "safe content")
        assert result["approved"] is True or result["approved"] == "pending"

    def test_code_action_needs_approval(self):
        """T8: Code changes need approval through initiative."""
        il = InitiativeLayer()
        result = il.propose("write_code", "def foo(): pass")
        # Should be pending or require approval
        assert result.get("approved") is not True or result.get("layers", {}).get("autonomy_check", {}).get("requires_approval") is True

    def test_rate_limiting(self):
        il = InitiativeLayer(max_initiatives_per_hour=2)
        il.propose("read", "1")
        il.propose("read", "2")
        result = il.propose("read", "3")
        assert not result["approved"]
        assert result["reason"] == "rate_limited"
