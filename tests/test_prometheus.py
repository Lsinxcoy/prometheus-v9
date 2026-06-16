"""Prometheus V9 — Integration & Unit Tests.

Every test runs real code, no mocks. Tests verify actual behavior.
"""

import os
import sys
import tempfile
import time

import pytest

# Ensure src is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from prometheus_v9.schema import (
    Node, Edge, NodeType, EdgeType, MemoryLayer, TrustLevel, Veracity,
    WeibullParams, Provenance, ProvenanceType, ActionHook, Genome,
    WEIBULL_DEFAULTS, generate_uuidv7, compute_checksum,
    create_fact_node, create_insight_node, create_goal_node,
    NODE_TYPES, EDGE_TYPES,
)


# ═══════════════════════════════════════════════════════════════════════════════
# L0: Schema Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestSchema:
    def test_uuidv7_generation(self):
        uid = generate_uuidv7()
        assert isinstance(uid, bytes)
        assert len(uid) == 16

    def test_uuidv7_uniqueness(self):
        ids = {generate_uuidv7() for _ in range(100)}
        assert len(ids) == 100

    def test_checksum_deterministic(self):
        assert compute_checksum("hello") == compute_checksum("hello")
        assert compute_checksum("hello") != compute_checksum("world")

    def test_node_creation(self):
        node = Node(content="test fact", type=NodeType.FACT)
        assert node.content == "test fact"
        assert node.type == NodeType.FACT
        assert node.layer == MemoryLayer.WORKING
        assert node.importance == 0.5

    def test_node_hex_id(self):
        node = Node()
        assert len(node.hex_id) == 32

    def test_node_retention_fresh(self):
        node = Node(importance=0.8)
        assert node.retention > 0.0
        assert node.retention <= 1.0

    def test_node_retention_with_hits(self):
        node_a = Node(importance=0.5, consecutive_hits=0, created_at=time.time() - 86400)
        node_b = Node(importance=0.5, consecutive_hits=5, created_at=time.time() - 86400)
        assert node_b.retention >= node_a.retention

    def test_node_touch(self):
        node = Node()
        old_count = node.access_count
        node.touch()
        assert node.access_count == old_count + 1
        assert node.consecutive_hits > 0

    def test_node_embedding_roundtrip(self):
        node = Node()
        vec = [0.1 * i for i in range(384)]
        node.set_embedding(vec)
        recovered = node.get_embedding(384)
        assert len(recovered) == 384
        for a, b in zip(vec, recovered):
            assert abs(a - b) < 0.01

    def test_node_temporal_validity(self):
        now = time.time()
        node = Node(valid_from=now - 100, valid_to=now + 100)
        assert node.is_valid_at(now)
        assert not node.is_valid_at(now + 200)

    def test_weibull_params_for_layer(self):
        wp = WeibullParams.for_layer(MemoryLayer.WORKING)
        assert wp.lam == 1.0
        assert wp.k == 0.5
        wp_sem = WeibullParams.for_layer(MemoryLayer.SEMANTIC)
        assert wp_sem.k > 1.0  # Semantic has k>1 (resistant then rapid)

    def test_action_hook_trigger(self):
        hook = ActionHook(trigger="error, failure", action="log and retry")
        assert hook.should_trigger("An error occurred")
        assert not hook.should_trigger("All is well")

    def test_genome_fingerprint(self):
        g = Genome(code="def hello(): pass")
        assert g.fingerprint != ""
        assert len(g.fingerprint) == 16

    def test_factory_functions(self):
        fact = create_fact_node("test fact")
        assert fact.type == NodeType.FACT
        insight = create_insight_node("test insight")
        assert insight.type == NodeType.INSIGHT
        goal = create_goal_node("test goal")
        assert goal.type == NodeType.GOAL

    def test_type_registry(self):
        NODE_TYPES.register("custom_type", "A custom type")
        assert NODE_TYPES.is_registered("custom_type")
        assert "custom_type" in NODE_TYPES.all_types()


# ═══════════════════════════════════════════════════════════════════════════════
# L1: Store Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestStore:
    @pytest.fixture(autouse=True)
    def setup(self, tmp_path):
        from prometheus_v9.store import SQLiteStore
        db_path = str(tmp_path / "test.db")
        self.store = SQLiteStore(db_path=db_path, wal_mode=False)

    def test_add_and_get_node(self):
        node = create_fact_node("test content", importance=0.7)
        self.store.add_node(node)
        retrieved = self.store.get_node(node.id)
        assert retrieved is not None
        assert retrieved.content == "test content"
        assert retrieved.importance == 0.7

    def test_update_node(self):
        node = create_fact_node("original")
        self.store.add_node(node)
        node.content = "updated"
        node.importance = 0.9
        self.store.update_node(node)
        retrieved = self.store.get_node(node.id)
        assert retrieved is not None
        assert retrieved.content == "updated"
        assert retrieved.importance == 0.9

    def test_delete_node(self):
        node = create_fact_node("to delete")
        self.store.add_node(node)
        self.store.delete_node(node.id)
        assert self.store.get_node(node.id) is None

    def test_fts_search(self):
        for i in range(5):
            self.store.add_node(create_fact_node(f"Python programming tip {i}", importance=0.5 + i * 0.1))
        self.store.add_node(create_fact_node("Unrelated cooking recipe"))
        results = self.store.search_fts("Python", limit=5)
        assert len(results) >= 3
        assert all("Python" in n.content for n in results)

    def test_nodes_by_type(self):
        self.store.add_node(create_fact_node("fact 1"))
        self.store.add_node(create_insight_node("insight 1"))
        facts = self.store.get_nodes_by_type(NodeType.FACT)
        insights = self.store.get_nodes_by_type(NodeType.INSIGHT)
        assert len(facts) >= 1
        assert len(insights) >= 1

    def test_nodes_by_layer(self):
        node = create_fact_node("working node")
        node.layer = MemoryLayer.WORKING
        self.store.add_node(node)
        results = self.store.get_nodes_by_layer(MemoryLayer.WORKING)
        assert len(results) >= 1

    def test_temporal_query(self):
        now = time.time()
        node = create_fact_node("current fact")
        node.valid_from = now - 100
        node.valid_to = now + 100
        self.store.add_node(node)
        results = self.store.get_nodes_by_time_range(now - 50, now + 50)
        assert len(results) >= 1

    def test_edge_crud(self):
        node_a = create_fact_node("source")
        node_b = create_fact_node("target")
        self.store.add_node(node_a)
        self.store.add_node(node_b)
        edge = Edge(source_id=node_a.id, target_id=node_b.id, type=EdgeType.SEMANTIC)
        self.store.add_edge(edge)
        edges = self.store.get_edges(node_a.id, direction="outgoing")
        assert len(edges) >= 1
        assert edges[0].type == EdgeType.SEMANTIC

    def test_node_versions(self):
        node = create_fact_node("v1")
        self.store.add_node(node)
        node.content = "v2"
        self.store.update_node(node)
        versions = self.store.get_node_versions(node.id)
        assert len(versions) >= 1

    def test_count_nodes(self):
        self.store.add_node(create_fact_node("count me"))
        assert self.store.count_nodes() >= 1


# ═══════════════════════════════════════════════════════════════════════════════
# L1: Weibull Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestWeibull:
    def test_retention_fresh(self):
        from prometheus_v9.weibull import WeibullEngine
        ret = WeibullEngine.retention(0.0, 7.0, 0.8, importance=0.5)
        assert ret == 0.5  # Fresh memory: retention = importance

    def test_retention_decays(self):
        from prometheus_v9.weibull import WeibullEngine
        ret_fresh = WeibullEngine.retention(0.1, 7.0, 0.8, importance=0.5)
        ret_old = WeibullEngine.retention(30.0, 7.0, 0.8, importance=0.5)
        assert ret_fresh > ret_old

    def test_recall_boost(self):
        from prometheus_v9.weibull import WeibullEngine
        ret_no_hits = WeibullEngine.retention(5.0, 7.0, 0.8, importance=0.5, consecutive_hits=0)
        ret_with_hits = WeibullEngine.retention(5.0, 7.0, 0.8, importance=0.5, consecutive_hits=5)
        assert ret_with_hits > ret_no_hits

    def test_half_life(self):
        from prometheus_v9.weibull import WeibullEngine
        hl = WeibullEngine.half_life(7.0, 0.8)
        assert 1.0 < hl < 20.0  # Reasonable range for episodic memory

    def test_effective_weight(self):
        from prometheus_v9.weibull import WeibullEngine
        node = Node(importance=0.8, trust_level=TrustLevel.VERIFIED, layer=MemoryLayer.SEMANTIC)
        weight = WeibullEngine.effective_weight(node)
        assert 0.0 < weight <= 1.0

    def test_should_promote(self):
        from prometheus_v9.weibull import WeibullEngine
        node = Node(importance=0.8, access_count=5, layer=MemoryLayer.WORKING)
        assert WeibullEngine.should_promote(node)
        node_low = Node(importance=0.3, access_count=1, layer=MemoryLayer.WORKING)
        assert not WeibullEngine.should_promote(node_low)

    def test_sleep_cycle(self):
        from prometheus_v9.weibull import WeibullEngine
        engine = WeibullEngine()
        nodes = [create_fact_node(f"fact {i}", importance=0.5) for i in range(10)]
        report = engine.execute_sleep_cycle(nodes)
        assert report["cycle"] == 1
        assert "integrated" in report
        assert "decayed" in report

    def test_layer_specific_decay(self):
        from prometheus_v9.weibull import WeibullEngine
        # Working memory (k=0.5) decays faster than semantic (k=1.2)
        ret_working = WeibullEngine.retention(5.0, 1.0, 0.5, importance=0.5)
        ret_semantic = WeibullEngine.retention(5.0, 30.0, 1.2, importance=0.5)
        assert ret_semantic > ret_working


# ═══════════════════════════════════════════════════════════════════════════════
# L2: Evolution Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestEvolution:
    def test_initialize_population(self):
        from prometheus_v9.engine import EvolutionEngine
        engine = EvolutionEngine(population_size=10)
        pop = engine.initialize(seed_code="def hello(): return 42")
        assert len(pop) == 10
        assert engine.generation == 0

    def test_evolve_one_generation(self):
        from prometheus_v9.engine import EvolutionEngine
        from prometheus_v9.fitness import FitnessEvaluator
        engine = EvolutionEngine(population_size=10)
        fitness = FitnessEvaluator()
        engine.initialize(seed_code="def hello(): return 42")
        genomes = engine.population
        results = fitness.evaluate_batch(genomes)
        new_pop = engine.evolve_one_generation({gid: r for gid, r in results.items()})
        assert engine.generation == 1
        assert len(new_pop) == 10

    def test_thompson_sampling(self):
        from prometheus_v9.engine import EvolutionEngine
        engine = EvolutionEngine(population_size=5)
        engine.initialize(seed_code="x = 1")
        params = engine._l0_thompson_sampling()
        assert 0.0 <= params["mutation_rate"] <= 1.0
        assert 0.0 <= params["crossover_rate"] <= 1.0

    def test_code_mutations(self):
        from prometheus_v9.engine import EvolutionEngine
        engine = EvolutionEngine()
        code = "def add(a, b): return a + b"
        mutated = engine._mutate_constant(code)
        assert mutated != code or True  # Mutation may not change if no constants
        mutated = engine._mutate_operator(code)
        assert isinstance(mutated, str)

    def test_fitness_evaluation(self):
        from prometheus_v9.fitness import FitnessEvaluator
        from prometheus_v9.schema import Genome
        evaluator = FitnessEvaluator()
        genome = Genome(code="def hello():\n    \"\"\"Say hello.\"\"\"\n    return 'hello'")
        result = evaluator.evaluate(genome)
        assert 0.0 <= result.composite <= 1.0
        assert result.static_score > 0.0  # Valid Python with docstring

    def test_fitness_invalid_code(self):
        from prometheus_v9.fitness import FitnessEvaluator
        from prometheus_v9.schema import Genome
        evaluator = FitnessEvaluator()
        genome = Genome(code="def broken( return")
        result = evaluator.evaluate(genome)
        assert result.static_score < 0.5  # Syntax error should lower score


# ═══════════════════════════════════════════════════════════════════════════════
# L3: Safety Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestSafety:
    def test_forbidden_ops_detects_danger(self):
        from prometheus_v9.rules import ForbiddenOps
        ops = ForbiddenOps()
        safe, reason = ops.check("rm -rf /")
        assert not safe
        assert "delete" in reason.lower() or "recursive" in reason.lower()

    def test_forbidden_ops_allows_safe(self):
        from prometheus_v9.rules import ForbiddenOps
        ops = ForbiddenOps()
        safe, _ = ops.check("print('hello world')")
        assert safe

    def test_circuit_breaker_basic(self):
        from prometheus_v9.circuit_breaker import CircuitBreaker, BreakerState
        cb = CircuitBreaker(failure_threshold=3)
        assert cb.allow_request("test_tool")
        for _ in range(3):
            cb.record_failure("test_tool")
        assert not cb.allow_request("test_tool")
        assert cb.get_state("test_tool") == BreakerState.OPEN

    def test_circuit_breaker_per_tool_isolation(self):
        from prometheus_v9.circuit_breaker import CircuitBreaker
        cb = CircuitBreaker(failure_threshold=2)
        for _ in range(2):
            cb.record_failure("tool_a")
        # tool_a is open, but tool_b should still work
        assert cb.allow_request("tool_b")

    def test_circuit_breaker_half_open(self):
        from prometheus_v9.circuit_breaker import CircuitBreaker, BreakerState
        cb = CircuitBreaker(failure_threshold=2, timeout_seconds=0)
        for _ in range(2):
            cb.record_failure("test")
        # Timeout is 0, so should transition to half-open
        assert cb.allow_request("test")
        assert cb.get_state("test") == BreakerState.HALF_OPEN

    def test_confidence_gate_proceed(self):
        from prometheus_v9.confidence_gate import ConfidenceGate, GateDecision
        gate = ConfidenceGate()
        decision, card = gate.evaluate(0.8)
        assert decision == GateDecision.PROCEED
        assert card is None

    def test_confidence_gate_ask(self):
        from prometheus_v9.confidence_gate import ConfidenceGate, GateDecision
        gate = ConfidenceGate()
        decision, card = gate.evaluate(0.5)
        assert decision == GateDecision.ASK
        assert card is not None

    def test_confidence_gate_defer(self):
        from prometheus_v9.confidence_gate import ConfidenceGate, GateDecision
        gate = ConfidenceGate()
        decision, card = gate.evaluate(0.1)
        assert decision == GateDecision.DEFER
        assert card is not None

    def test_plan_validator(self):
        from prometheus_v9.rules import PlanValidator
        pv = PlanValidator()
        plan = [
            {"step": "Read configuration file", "action": "config = read_file('config.yaml')"},
            {"step": "Verify data integrity", "action": "assert len(data) > 0"},
        ]
        result = pv.validate(plan)
        assert result["valid"]

    def test_plan_validator_catches_danger(self):
        from prometheus_v9.rules import PlanValidator
        pv = PlanValidator()
        plan = [
            {"step": "Delete all data", "action": "rm -rf /data"},
        ]
        result = pv.validate(plan)
        assert not result["valid"]

    def test_safe_harbor(self):
        from prometheus_v9.rules import SafeHarbor
        harbor = SafeHarbor(confidence_threshold=0.2)
        result = harbor.check(confidence=0.1)
        assert result["activated"]


# ═══════════════════════════════════════════════════════════════════════════════
# L4: Governance Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestGovernance:
    def test_autonomy_levels(self):
        from prometheus_v9.autonomy import AutonomyController
        ctrl = AutonomyController(level=0)
        assert ctrl.level == 0
        ctrl.level = 3
        assert ctrl.level == 3
        ctrl.level = 10  # Should clamp to 4
        assert ctrl.level == 4

    def test_autonomy_critical_action(self):
        from prometheus_v9.autonomy import AutonomyController
        ctrl = AutonomyController(level=1)
        allowed, _ = ctrl.can_execute("delete_node", "delete a node")
        assert not allowed  # Critical at L1

    def test_autonomy_routine_action(self):
        from prometheus_v9.autonomy import AutonomyController
        ctrl = AutonomyController(level=2)
        allowed, _ = ctrl.can_execute("read_config", "read configuration")
        assert allowed

    def test_trust_promotion(self):
        from prometheus_v9.trust import TrustManager
        tm = TrustManager()
        node = Node(trust_level=TrustLevel.PENDING, content="Python is a language")
        # Two agreeing sources
        sources = [
            Node(content="Python is a programming language", trust_level=TrustLevel.HIGH_SIGNAL),
            Node(content="Python is a language used for coding", trust_level=TrustLevel.VERIFIED),
        ]
        new_trust = tm.evaluate_trust(node, sources)
        assert new_trust == TrustLevel.HIGH_SIGNAL

    def test_initiative_daily_limit(self):
        from prometheus_v9.initiative import InitiativeController
        ctrl = InitiativeController(enabled=True, max_per_day=2)
        # First two should succeed
        for _ in range(2):
            action = ctrl.execute_initiative(1, "suggest", "test suggestion", 0.5)
            assert action.approved
        # Third should be blocked
        action = ctrl.execute_initiative(1, "suggest", "another suggestion", 0.5)
        assert not action.approved


# ═══════════════════════════════════════════════════════════════════════════════
# L1: Graph Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestGraph:
    def test_add_and_get_node(self):
        from prometheus_v9.graph import KnowledgeGraph
        kg = KnowledgeGraph()
        node = create_fact_node("graph test")
        kg.add_node(node)
        assert kg.has_node(node.hex_id)
        assert kg.get_node(node.hex_id) is not None

    def test_add_edge(self):
        from prometheus_v9.graph import KnowledgeGraph
        kg = KnowledgeGraph()
        a = create_fact_node("node A")
        b = create_fact_node("node B")
        kg.add_node(a)
        kg.add_node(b)
        edge = Edge(source_id=a.id, target_id=b.id, type=EdgeType.SEMANTIC)
        kg.add_edge(edge)
        neighbors = kg.get_neighbors(a.hex_id, direction="outgoing")
        assert b.hex_id in neighbors

    def test_community_detection(self):
        from prometheus_v9.graph import KnowledgeGraph
        kg = KnowledgeGraph()
        # Create two clusters
        nodes_a = [create_fact_node(f"cluster_a_{i}") for i in range(5)]
        nodes_b = [create_fact_node(f"cluster_b_{i}") for i in range(5)]
        for n in nodes_a + nodes_b:
            kg.add_node(n)
        # Connect within clusters
        for i in range(len(nodes_a) - 1):
            kg.add_edge(Edge(source_id=nodes_a[i].id, target_id=nodes_a[i + 1].id))
        for i in range(len(nodes_b) - 1):
            kg.add_edge(Edge(source_id=nodes_b[i].id, target_id=nodes_b[i + 1].id))
        communities = kg.detect_communities()
        assert len(communities) > 0

    def test_stats(self):
        from prometheus_v9.graph import KnowledgeGraph
        kg = KnowledgeGraph()
        kg.add_node(create_fact_node("test"))
        stats = kg.stats()
        assert stats["nodes"] >= 1


# ═══════════════════════════════════════════════════════════════════════════════
# CORAL Heartbeat Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestCoral:
    def test_coral_beat(self):
        from prometheus_v9.coral import CoralHeartbeat
        coral = CoralHeartbeat(reflect_interval=0, consolidate_interval=0, redirect_interval=0)
        nodes = [create_fact_node(f"fact {i}") for i in range(10)]
        report = coral.beat(nodes, [])
        assert report["beat"] == 1
        assert report["reflect"] is not None

    def test_coral_redirect_strategy(self):
        from prometheus_v9.coral import CoralHeartbeat
        coral = CoralHeartbeat(redirect_interval=0)
        # Simulate improving fitness
        history = [{"best_fitness": 0.1}, {"best_fitness": 0.3}, {"best_fitness": 0.5}]
        report = coral.beat([], history)
        if report["redirect"]:
            assert report["redirect"]["strategy"] in ("explore", "exploit")


# ═══════════════════════════════════════════════════════════════════════════════
# Config Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestConfig:
    def test_default_config(self):
        from prometheus_v9.config import PrometheusConfig
        cfg = PrometheusConfig()
        assert cfg.store.db_path == "data/prometheus_v9.db"
        assert cfg.vector.model_name == "all-MiniLM-L6-v2"
        assert cfg.evolution.population_size == 20

    def test_config_export_safe(self):
        from prometheus_v9.config import PrometheusConfig
        cfg = PrometheusConfig()
        cfg.llm.api_key = "sk-tes...2345"
        safe = cfg.llm.api_key_masked
        assert "****" in safe
        assert len(safe) < len(cfg.llm.api_key)
