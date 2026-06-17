"""Tests for Life entry point (T2: 集体>个体)."""
from prometheus_v9 import Life


class TestLife:
    def test_initialization(self, tmp_db):
        life = Life(db_path=tmp_db)
        assert life.store is not None
        assert life.engine is not None
        assert life.safety is not None
        assert life.autonomy is not None
        assert life.pipeline is not None
        assert life.coral is not None
        assert life.dream is not None

    def test_evolve(self, tmp_db):
        life = Life(db_path=tmp_db)
        results = life.evolve(steps=2)
        assert len(results) == 2
        assert "generation" in results[0]
        assert "fitness" in results[0]

    def test_remember_and_recall(self, tmp_db):
        life = Life(db_path=tmp_db)
        nid = life.remember("test memory content", tags=["test"])
        assert nid is not None
        results = life.recall("test memory")
        assert len(results) >= 1

    def test_dream_cycle(self, tmp_db):
        life = Life(db_path=tmp_db)
        result = life.dream_cycle()
        assert "insights" in result

    def test_reflect(self, tmp_db):
        life = Life(db_path=tmp_db)
        result = life.reflect("task1", "success", insights=["learned"])
        assert result["task"] == "task1"

    def test_status(self, tmp_db):
        life = Life(db_path=tmp_db)
        status = life.status()
        assert status["version"] == "9.0.0"
        assert "evolution_layers" in status
        assert status["evolution_layers"] == 12

    def test_12_layers_all_execute(self, tmp_db):
        """Verification #1: All 12 layers produce EvolutionResult."""
        life = Life(db_path=tmp_db)
        genome, results = life.engine.evolve_single_step(life.genome)
        assert len(results) == 12
        for r in results:
            assert hasattr(r, "layer")
            assert hasattr(r, "success")
            assert hasattr(r, "fitness_delta")

    def test_t5_organ_degradation(self, tmp_db):
        """Verification #5: Degrading organ doesn't crash system."""
        life = Life(db_path=tmp_db)
        life.pipeline.degrade_organ("nuwa")
        # System should still work
        results = life.evolve(steps=1)
        assert len(results) == 1

    def test_t8_code_needs_approval(self, tmp_db):
        """Verification #6: L4 code layer auto_apply=False."""
        life = Life(db_path=tmp_db)
        from prometheus_v9.engine import L4Code
        from prometheus_v9.schema import Genome
        layer = L4Code()
        genome = Genome(code="def foo(): pass", config={}, skills=[], prompts=[], tools=[])
        from prometheus_v9.engine import EvolutionContext
        result = layer.execute(EvolutionContext(), genome)
        assert result.output["auto_apply"] is False
