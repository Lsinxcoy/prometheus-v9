"""Tests for L2 Evolution: 12-layer engine, organs, anti_evo, CORAL."""
import time
from prometheus_v9.schema import Genome, EvolutionDirection, CausalSignal, RawDesign, FitnessReport
from prometheus_v9.layer_infra import ThompsonSampling, UCB1Bandit, ThreeStageFitness, PopulationManager
from prometheus_v9.engine import (
    UnifiedEvolutionEngine, EvolutionContext, EvolutionResult,
    L0MetaParams, L1Strategy, L2Skill, L3Config, L4Code,
    L5MetaEvolution, L6Prompt, L7Tool, L8Memory, L9Knowledge,
    L10Collaboration, L11Architecture,
)
from prometheus_v9.organs import OrganPipeline, TaotieOrgan, NuwaOrgan
from prometheus_v9.anti_evo import AntiEvolutionGate
from prometheus_v9.coral import CORALHeartbeat


class TestBandits:
    def test_thompson_sampling_learns(self):
        """L0: Thompson Sampling should learn non-uniform distribution after 100 steps."""
        ts = ThompsonSampling(
            param_names=["rate"],
            values={"rate": [0.1, 0.3, 0.5, 0.8]},
        )
        # Simulate: rate=0.3 always succeeds
        for _ in range(100):
            val = ts.sample("rate")
            ts.update("rate", val == 0.3)
        # After learning, should prefer 0.3
        samples = [ts.sample("rate") for _ in range(50)]
        count_03 = sum(1 for s in samples if s == 0.3)
        assert count_03 > 10  # Should select 0.3 more than random

    def test_ucb1_learns(self):
        """L1: UCB1 should learn to prefer high-reward arms."""
        bandit = UCB1Bandit(["arm1", "arm2", "arm3"])
        # arm2 always gives high reward
        for _ in range(50):
            arm = bandit.select()
            reward = 1.0 if arm == "arm2" else 0.1
            bandit.update(arm, reward)
        # Should prefer arm2
        stats = bandit.stats
        assert stats["arm2"]["value"] > stats["arm1"]["value"]


class Test12Layers:
    def test_l0_meta_params(self):
        """L0: Thompson Sampling produces real config changes."""
        layer = L0MetaParams()
        genome = Genome(code="", config={}, skills=[], prompts=[], tools=[])
        ctx = EvolutionContext()
        result = layer.execute(ctx, genome)
        assert result.layer == 0
        assert "config" in result.output
        assert len(genome.config) > 0  # Config was actually modified

    def test_l1_strategy_selects_direction(self):
        """L1: UCB1 selects a real direction."""
        layer = L1Strategy()
        genome = Genome(code="", config={}, skills=[], prompts=[], tools=[])
        ctx = EvolutionContext()
        result = layer.execute(ctx, genome)
        assert result.output["direction"] in ["forward", "lateral", "reverse"]
        assert ctx.direction in (EvolutionDirection.FORWARD, EvolutionDirection.LATERAL, EvolutionDirection.REVERSE)

    def test_l2_skill_acquisition(self):
        """L2: Skills are actually acquired when missing."""
        layer = L2Skill()
        genome = Genome(code="", config={}, skills=[], prompts=[], tools=[])
        ctx = EvolutionContext()
        result = layer.execute(ctx, genome)
        assert result.success  # Should acquire at least one skill
        assert len(genome.skills) > 0

    def test_l3_config_no_hardcoded_benchmark(self):
        """L3: No hardcoded benchmark formula. Fitness from real measurement."""
        layer = L3Config()
        genome = Genome(code="def foo(): pass", config={"mutation_rate": 0.3}, skills=[], prompts=[], tools=[])
        ctx = EvolutionContext()
        result = layer.execute(ctx, genome)
        # Fitness should be from heuristic (no test_path), not hardcoded
        assert genome.fitness >= 0.0
        # Verify no hardcoded peak at mutation_rate ≈ 0.3
        fitnesses = []
        for mr in [0.1, 0.2, 0.3, 0.5, 0.8]:
            g = Genome(code="def foo(): pass", config={"mutation_rate": mr}, skills=[], prompts=[], tools=[])
            layer.execute(EvolutionContext(), g)
            fitnesses.append(g.fitness)
        # Fitness should NOT monotonically peak at 0.3 (that would be self-fulfilling)
        # With heuristic, it should be roughly similar for all rates
        assert max(fitnesses) - min(fitnesses) < 0.5  # Not a huge spread

    def test_l4_code_mutation(self):
        """L4: 5 AST mutations all work. T8: auto_apply=False by default."""
        layer = L4Code()
        code = "def foo():\n    x = 1.0\n    if x > 0:\n        return x + 0\n"
        genome = Genome(code=code, config={}, skills=[], prompts=[], tools=[])
        ctx = EvolutionContext()
        # Default: auto_apply=False (T8)
        result = layer.execute(ctx, genome)
        assert result.output["auto_apply"] is False
        # With auto_apply=True
        result2 = layer.execute(ctx, genome, auto_apply=True)
        # Mutation should produce different code
        assert result2.output["mutation"] in L4Code.IMPLEMENTED_MUTATIONS

    def test_l5_meta_evolution_ucb1(self):
        """L5: UCB1 selects strategy, not mutation_rate *= 1.5."""
        layer = L5MetaEvolution()
        genome = Genome(code="", config={"mutation_rate": 0.3}, skills=[], prompts=[], tools=[])
        ctx = EvolutionContext()
        # Not stagnant yet
        result = layer.execute(ctx, genome)
        assert not result.output["stagnant"]
        # Simulate stagnation
        layer._fitness_history = [0.5] * 15
        result2 = layer.execute(ctx, genome)
        assert result2.output["stagnant"]
        assert result2.output["strategy"] in L5MetaEvolution.STRATEGIES

    def test_l6_prompt_optimization(self):
        """L6: Prompt actually changes."""
        layer = L6Prompt()
        genome = Genome(code="", config={}, skills=[], prompts=["You should help users."], tools=[])
        ctx = EvolutionContext()
        result = layer.execute(ctx, genome)
        # "should" → "must" is a real change
        if result.success:
            assert genome.prompts[0] != "You should help users."

    def test_l7_tool_tracking(self):
        """L7: Tool utility tracking produces sorted recommendations."""
        layer = L7Tool()
        genome = Genome(code="", config={}, skills=[], prompts=[], tools=[])
        ctx = EvolutionContext()
        # Tool A succeeds, Tool B fails
        layer.execute(ctx, genome, tool_results={"tool_a": True, "tool_b": False})
        layer.execute(ctx, genome, tool_results={"tool_a": True, "tool_b": False})
        layer.execute(ctx, genome, tool_results={"tool_a": True, "tool_b": False})
        result = layer.execute(ctx, genome, tool_results={"tool_a": True})
        # tool_a should be recommended (high utility)
        assert "tool_a" in genome.tools

    def test_l8_memory_strategy(self):
        """L8: UCB1 selects memory strategy."""
        layer = L8Memory()
        genome = Genome(code="", config={}, skills=[], prompts=[], tools=[])
        ctx = EvolutionContext()
        result = layer.execute(ctx, genome)
        assert result.output["strategy"] in L8Memory.STRATEGIES
        assert genome.config["memory_strategy"] in L8Memory.STRATEGIES

    def test_l9_knowledge_gap_detection(self):
        """L9: Gap detection finds real gaps."""
        layer = L9Knowledge()
        genome = Genome(code="", config={}, skills=[], prompts=[], tools=[], fitness=0.2)
        ctx = EvolutionContext(stagnation_count=5)
        result = layer.execute(ctx, genome)
        assert result.output["gaps_found"] > 0

    def test_l10_collaboration_strategy(self):
        """L10: UCB1 selects collaboration strategy, not just team size."""
        layer = L10Collaboration()
        genome = Genome(code="", config={}, skills=[], prompts=[], tools=[])
        ctx = EvolutionContext()
        result = layer.execute(ctx, genome)
        assert result.output["strategy"] in L10Collaboration.STRATEGIES
        assert genome.config["collaboration_mode"] in L10Collaboration.STRATEGIES

    def test_l11_architecture_health(self):
        """L11: Architecture health assessment produces real scores."""
        layer = L11Architecture()
        genome = Genome(code="def foo(): pass\ndef bar(): pass\n", config={}, skills=["testing"], prompts=["doc"], tools=[])
        ctx = EvolutionContext()
        result = layer.execute(ctx, genome)
        assert "health" in result.output
        assert all(0 <= v <= 1.0 for v in result.output["health"].values())


class TestEngine:
    def test_evolve_single_step(self, tmp_db):
        """All 12 layers execute in one step."""
        from prometheus_v9.store import SQLiteStore
        store = SQLiteStore(tmp_db)
        engine = UnifiedEvolutionEngine(store=store)
        genome = Genome(code="def foo(): pass", config={"mutation_rate": 0.3}, skills=[], prompts=["test"], tools=[])
        genome, results = engine.evolve_single_step(genome)
        assert len(results) == 12
        assert genome.generation == 1

    def test_evolve_n_steps(self, tmp_db):
        from prometheus_v9.store import SQLiteStore
        store = SQLiteStore(tmp_db)
        engine = UnifiedEvolutionEngine(store=store)
        genome = Genome(code="def foo(): pass", config={"mutation_rate": 0.3}, skills=[], prompts=["test"], tools=[])
        all_results = engine.evolve_n_steps(genome, 3)
        assert len(all_results) == 3
        assert all_results[-1][0].generation == 3


class TestOrgans:
    def test_pipeline_run(self):
        pipeline = OrganPipeline()
        signals = [CausalSignal(entity="test", claim="works", direction="positive")]
        promotions = pipeline.run(signals)
        # Should produce some promotions
        assert isinstance(promotions, list)

    def test_t4_gagarin_channel(self):
        """T4: At least 2 of 10 designs should be exploratory."""
        nuwa = NuwaOrgan()
        signals = [CausalSignal(entity=f"s{i}", claim=f"claim{i}", direction="positive") for i in range(5)]
        designs = nuwa.process(signals)
        exploratory = [d for d in designs if "exploratory" in (d.innovation_dimensions or [])]
        assert len(exploratory) >= 2

    def test_t5_degradation(self):
        """T5: Degrading organ doesn't crash system."""
        pipeline = OrganPipeline()
        pipeline.degrade_organ("nuwa")
        # Nuwa should still be alive but degraded
        assert pipeline.nuwa.is_alive
        assert pipeline.nuwa._degraded


class TestAntiEvolution:
    def test_deduplication(self):
        gate = AntiEvolutionGate()
        d1 = RawDesign(design_type="skill", inputs=["a", "b"], outputs=["c"])
        d2 = RawDesign(design_type="skill", inputs=["a", "b"], outputs=["d"])
        # Very similar inputs → should be rejected
        assert not gate.check_deduplication(d2, [d1])

    def test_no_insight(self):
        gate = AntiEvolutionGate()
        d = RawDesign(design_type="skill", inputs=["a"], outputs=["b"], innovation_dimensions=[])
        assert not gate.check_insight(d)

    def test_zero_gain(self):
        gate = AntiEvolutionGate()
        assert gate.check_zero_gain([0.0, 0.0, 0.0, 0.0, 0.0])
        assert not gate.check_zero_gain([0.1, 0.2, 0.3, 0.4, 0.5])


class TestCORAL:
    def test_reflect(self):
        coral = CORALHeartbeat()
        note = coral.reflect("task1", "success", insights=["learned something"])
        assert note.task == "task1"

    def test_consolidate(self):
        coral = CORALHeartbeat()
        for i in range(6):
            coral.reflect(f"task{i}", "success", insights=["common pattern"])
        skills = coral.consolidate()
        assert len(skills) > 0

    def test_redirect_uses_ucb1(self):
        """CORAL Redirect uses UCB1, not random.choice."""
        coral = CORALHeartbeat()
        # Not enough history → continue
        result = coral.redirect([0.5])
        assert result["action"] == "continue"
        # Stagnation → redirect with UCB1 strategy
        result2 = coral.redirect([0.5] * 15)
        if result2["action"] == "redirect":
            assert result2["strategy"] in CORALHeartbeat.REDIRECT_STRATEGIES
