#!/usr/bin/env python
'''Run all Prometheus V9 tests manually.'''
import sys
import traceback
import tempfile
import os

passed = 0
failed = 0
errors = []

def test(name, fn):
    global passed, failed
    try:
        fn()
        print(f"  PASS: {name}")
        passed += 1
    except Exception as e:
        print(f"  FAIL: {name} -> {e}")
        failed += 1
        errors.append((name, e))

print("=" * 60)
print("Prometheus V9 Verification Tests")
print("=" * 60)

# ── L0 Foundation ──
print("\n--- L0 Foundation ---")

def test_schema_node():
    from prometheus_v9.schema import Node, NodePayload, NodeType, MemoryLayer
    n = Node(payload=NodePayload(content="hello"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC)
    assert n.type == NodeType.NOTE
    assert n.layer == MemoryLayer.EPISODIC
    assert len(n.id) == 16
test("schema_node_creation", test_schema_node)

def test_schema_genome():
    from prometheus_v9.schema import Genome
    g = Genome(code="def foo(): pass", config={"mutation_rate": 0.3}, skills=["search"], prompts=["test"], tools=["web"])
    assert g.fitness == 0.0
    assert "search" in g.skills
test("schema_genome", test_schema_genome)

def test_schema_types_count():
    from prometheus_v9.schema import NodeType, EdgeType
    assert len(NodeType) >= 15
    assert len(EdgeType) >= 13
test("schema_types_count", test_schema_types_count)

def test_utils_uuidv7():
    from prometheus_v9.utils import uuidv7
    ids = [uuidv7() for _ in range(100)]
    assert len(set(ids)) == 100
test("utils_uuidv7_unique", test_utils_uuidv7)

def test_utils_deterministic_rowid():
    from prometheus_v9.utils import deterministic_rowid
    nid = b"\x01\x02" * 8
    assert deterministic_rowid(nid) == deterministic_rowid(nid)
test("utils_deterministic_rowid", test_utils_deterministic_rowid)

def test_utils_entropy():
    from prometheus_v9.utils import compute_entropy
    assert compute_entropy([0.25, 0.25, 0.25, 0.25]) > 1.0
    assert compute_entropy([1.0]) == 0.0
test("utils_compute_entropy", test_utils_entropy)

def test_utils_jaccard():
    from prometheus_v9.utils import jaccard_similarity
    assert jaccard_similarity({"a", "b"}, {"a", "b"}) == 1.0
    assert jaccard_similarity({"a"}, {"b"}) == 0.0
test("utils_jaccard_similarity", test_utils_jaccard)

def test_events_pubsub():
    from prometheus_v9.events import EventBus
    bus = EventBus()
    received = []
    bus.subscribe("test_topic", lambda e: received.append(e))
    bus.publish("test_topic", {"key": "value"}, source="test")
    assert len(received) == 1
    assert received[0].payload["key"] == "value"
test("events_pubsub", test_events_pubsub)

# ── L1 Memory ──
print("\n--- L1 Memory ---")
tmpdir = tempfile.mkdtemp()

def test_store_crud():
    from prometheus_v9.store import SQLiteStore
    from prometheus_v9.schema import Node, NodePayload, NodeType, MemoryLayer
    db = os.path.join(tmpdir, "test1.db")
    store = SQLiteStore(db)
    node = Node(payload=NodePayload(content="test content"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC, tags=["test"])
    nid = store.add_node(node)
    retrieved = store.get_node(nid)
    assert retrieved is not None
    assert retrieved.payload.content == "test content"
test("store_crud", test_store_crud)

def test_store_fts():
    from prometheus_v9.store import SQLiteStore
    from prometheus_v9.schema import Node, NodePayload, NodeType, MemoryLayer
    db = os.path.join(tmpdir, "test2.db")
    store = SQLiteStore(db)
    store.add_node(Node(payload=NodePayload(content="machine learning algorithms"), type=NodeType.NOTE, layer=MemoryLayer.SEMANTIC))
    store.add_node(Node(payload=NodePayload(content="cooking recipes"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC))
    results = store.search_fts("machine learning", 5)
    assert len(results) >= 1
test("store_fts_search", test_store_fts)

def test_store_persistence():
    from prometheus_v9.store import SQLiteStore
    from prometheus_v9.schema import Node, NodePayload, NodeType, MemoryLayer
    db = os.path.join(tmpdir, "test3.db")
    s1 = SQLiteStore(db)
    s1.add_node(Node(payload=NodePayload(content="persistent"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC))
    s2 = SQLiteStore(db)
    assert s2.get_node_count() >= 1
test("store_cross_process_persistence", test_store_persistence)

def test_dualtrack_isolation():
    from prometheus_v9.store import SQLiteStore, DualTrackMemory
    from prometheus_v9.schema import Node, NodePayload, NodeType, MemoryLayer, TrustLevel
    db = os.path.join(tmpdir, "test4.db")
    store = SQLiteStore(db)
    dt = DualTrackMemory(store)
    agent_node = Node(payload=NodePayload(content="agent secret"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC)
    nid = dt.add_agent_memory(agent_node)
    assert not dt.bridge_to_user(nid)  # PENDING trust
    node2 = Node(payload=NodePayload(content="verified"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC, trust_level=TrustLevel.HIGH_SIGNAL)
    nid2 = dt.add_agent_memory(node2)
    assert dt.bridge_to_user(nid2)  # HIGH_SIGNAL trust
test("dualtrack_isolation_and_bridge", test_dualtrack_isolation)

def test_vector_search():
    from prometheus_v9.vector import NumpyVecBackend
    vec = NumpyVecBackend(dim=4)
    vec.add(b"\x01" * 16, [1.0, 0.0, 0.0, 0.0])
    vec.add(b"\x02" * 16, [0.0, 1.0, 0.0, 0.0])
    results = vec.search([1.0, 0.0, 0.0, 0.0], top_k=2)
    assert len(results) >= 1
    assert results[0][1] > 0.9
test("vector_cosine_search", test_vector_search)

def test_weibull():
    from prometheus_v9.lifecycle import WeibullForgetting
    w = WeibullForgetting()
    assert w.retention(0) == 1.0
    assert w.retention(86400) < 1.0
test("weibull_forgetting_curve", test_weibull)

# ── L2 Evolution ──
print("\n--- L2 Evolution ---")

def test_ucb1_learns():
    from prometheus_v9.layer_infra import UCB1Bandit
    bandit = UCB1Bandit(["arm1", "arm2", "arm3"])
    for _ in range(50):
        arm = bandit.select()
        reward = 1.0 if arm == "arm2" else 0.1
        bandit.update(arm, reward)
    stats = bandit.stats
    assert stats["arm2"]["value"] > stats["arm1"]["value"]
test("ucb1_learns_preference", test_ucb1_learns)

def test_thompson_learns():
    from prometheus_v9.layer_infra import ThompsonSampling
    ts = ThompsonSampling(param_names=["rate"], values={"rate": [0.1, 0.3, 0.5, 0.8]})
    for _ in range(100):
        val = ts.sample("rate")
        ts.update("rate", val == 0.3)
    samples = [ts.sample("rate") for _ in range(50)]
    count_03 = sum(1 for s in samples if s == 0.3)
    assert count_03 > 10
test("thompson_sampling_learns", test_thompson_learns)

def test_12_layers_all_execute():
    from prometheus_v9.engine import UnifiedEvolutionEngine
    from prometheus_v9.schema import Genome
    db = os.path.join(tmpdir, "test_evo.db")
    from prometheus_v9.store import SQLiteStore
    store = SQLiteStore(db)
    engine = UnifiedEvolutionEngine(store=store)
    genome = Genome(code="def foo(): pass", config={"mutation_rate": 0.3}, skills=[], prompts=["test"], tools=[])
    genome, results = engine.evolve_single_step(genome)
    assert len(results) == 12
    assert genome.generation == 1
test("12_layers_all_execute", test_12_layers_all_execute)

def test_l0_meta_params():
    from prometheus_v9.engine import L0MetaParams, EvolutionContext
    from prometheus_v9.schema import Genome
    layer = L0MetaParams()
    genome = Genome(code="", config={}, skills=[], prompts=[], tools=[])
    result = layer.execute(EvolutionContext(), genome)
    assert result.layer == 0
    assert len(genome.config) > 0
test("l0_meta_params_real_change", test_l0_meta_params)

def test_l1_strategy_direction():
    from prometheus_v9.engine import L1Strategy, EvolutionContext
    from prometheus_v9.schema import Genome, EvolutionDirection
    layer = L1Strategy()
    genome = Genome(code="", config={}, skills=[], prompts=[], tools=[])
    ctx = EvolutionContext()
    result = layer.execute(ctx, genome)
    assert result.output["direction"] in ["forward", "lateral", "reverse"]
test("l1_strategy_direction", test_l1_strategy_direction)

def test_l4_code_t8():
    from prometheus_v9.engine import L4Code, EvolutionContext
    from prometheus_v9.schema import Genome
    layer = L4Code()
    genome = Genome(code="def foo():\n    x = 1.0\n", config={}, skills=[], prompts=[], tools=[])
    result = layer.execute(EvolutionContext(), genome)
    assert result.output["auto_apply"] is False  # T8
test("l4_code_t8_gate", test_l4_code_t8)

def test_l5_meta_ucb1():
    from prometheus_v9.engine import L5MetaEvolution, EvolutionContext
    from prometheus_v9.schema import Genome
    layer = L5MetaEvolution()
    genome = Genome(code="", config={"mutation_rate": 0.3}, skills=[], prompts=[], tools=[])
    layer._fitness_history = [0.5] * 15
    result = layer.execute(EvolutionContext(), genome)
    assert result.output["stagnant"]
    assert result.output["strategy"] in L5MetaEvolution.STRATEGIES
test("l5_meta_ucb1_not_random", test_l5_meta_ucb1)

def test_l10_collaboration():
    from prometheus_v9.engine import L10Collaboration, EvolutionContext
    from prometheus_v9.schema import Genome
    layer = L10Collaboration()
    genome = Genome(code="", config={}, skills=[], prompts=[], tools=[])
    result = layer.execute(EvolutionContext(), genome)
    assert result.output["strategy"] in L10Collaboration.STRATEGIES
    assert genome.config["collaboration_mode"] in L10Collaboration.STRATEGIES
test("l10_collaboration_strategy", test_l10_collaboration)

def test_t4_gagarin():
    from prometheus_v9.organs import NuwaOrgan
    from prometheus_v9.schema import CausalSignal
    nuwa = NuwaOrgan()
    signals = [CausalSignal(entity=f"s{i}", claim=f"c{i}", direction="positive") for i in range(5)]
    designs = nuwa.process(signals)
    exploratory = [d for d in designs if "exploratory" in (d.innovation_dimensions or [])]
    assert len(exploratory) >= 2
test("t4_gagarin_channel", test_t4_gagarin)

def test_t5_degradation():
    from prometheus_v9.organs import OrganPipeline
    pipeline = OrganPipeline()
    pipeline.degrade_organ("nuwa")
    assert pipeline.nuwa.is_alive
    assert pipeline.nuwa._degraded
test("t5_organ_degradation", test_t5_degradation)

def test_coral_redirect_ucb1():
    from prometheus_v9.coral import CORALHeartbeat
    coral = CORALHeartbeat()
    result = coral.redirect([0.5] * 15)
    if result["action"] == "redirect":
        assert result["strategy"] in CORALHeartbeat.REDIRECT_STRATEGIES
test("coral_redirect_ucb1", test_coral_redirect_ucb1)

# ── L3 Safety ──
print("\n--- L3 Safety ---")

def test_breaker_states():
    from prometheus_v9.breaker import PerToolCircuitBreaker, BreakerState, BreakerConfig
    cb = PerToolCircuitBreaker(BreakerConfig(failure_threshold=3))
    assert cb.get_state("tool1") == BreakerState.CLOSED
    for _ in range(3):
        cb.record_failure("tool1")
    assert cb.get_state("tool1") == BreakerState.OPEN
    assert not cb.can_execute("tool1")
test("breaker_state_machine", test_breaker_states)

def test_gate_confidence():
    from prometheus_v9.gate import ConfidenceGate, GateDecision
    gate = ConfidenceGate()
    assert gate.evaluate("safe", "code", 0.9).decision == GateDecision.PROCEED
    assert gate.evaluate("risky", "code", 0.3).decision == GateDecision.DEFER
test("gate_confidence_levels", test_gate_confidence)

def test_validator():
    from prometheus_v9.validator import ChainValidator
    v = ChainValidator()
    r = v.validate("def foo():\n    return 42\n")
    assert r.valid
    assert r.dimensions["syntax"] == 1.0
test("validator_syntax_check", test_validator)

def test_safety_manager():
    from prometheus_v9.manager import SafetyManager
    sm = SafetyManager()
    r = sm.check("safe_tool", "def foo(): pass", confidence=0.9)
    assert r["allowed"]
test("safety_manager_full_check", test_safety_manager)

# ── L4 Governance ──
print("\n--- L4 Governance ---")

def test_t8_code_never_auto():
    from prometheus_v9.autonomy import AutonomyManager, AutonomyLevel
    am = AutonomyManager(default_level=AutonomyLevel.L4_FULL_AUTO)
    d = am.decide("write_code")
    assert not d.auto_execute
    assert d.requires_approval
test("t8_code_never_auto", test_t8_code_never_auto)

def test_trust_upgrade():
    from prometheus_v9.trust import TrustManager, TrustLevel
    tm = TrustManager()
    for _ in range(6):
        tm.record_outcome("e1", True)
    level = tm.get_trust("e1")
    assert level in (TrustLevel.HIGH_SIGNAL, TrustLevel.VERIFIED)
test("trust_upgrade_path", test_trust_upgrade)

def test_moat_assessment():
    from prometheus_v9.trust import TrustManager
    tm = TrustManager()
    a = tm.moat_assess("good content", "verified_source")
    assert 0 <= a.overall <= 1.0
test("moat_3_layer_assessment", test_moat_assessment)

# ── Life Integration ──
print("\n--- Life Integration ---")

def test_life_init():
    from prometheus_v9 import Life
    db = os.path.join(tmpdir, "test_life.db")
    life = Life(db_path=db)
    assert life.store is not None
    assert life.engine is not None
    assert life.safety is not None
test("life_initialization", test_life_init)

def test_life_evolve():
    from prometheus_v9 import Life
    db = os.path.join(tmpdir, "test_life2.db")
    life = Life(db_path=db)
    results = life.evolve(steps=2)
    assert len(results) == 2
test("life_evolve_2_steps", test_life_evolve)

def test_life_remember_recall():
    from prometheus_v9 import Life
    db = os.path.join(tmpdir, "test_life3.db")
    life = Life(db_path=db)
    nid = life.remember("test memory content", tags=["test"])
    assert nid is not None
    results = life.recall("test memory")
    assert len(results) >= 1
test("life_remember_recall", test_life_remember_recall)

def test_life_status():
    from prometheus_v9 import Life
    db = os.path.join(tmpdir, "test_life4.db")
    life = Life(db_path=db)
    status = life.status()
    assert status["version"] == "9.0.0"
    assert status["evolution_layers"] == 12
test("life_status", test_life_status)

# ── Summary ──
print("\n" + "=" * 60)
print(f"Results: {passed} passed, {failed} failed, {passed + failed} total")
if errors:
    print("\nFailures:")
    for name, e in errors:
        print(f"  {name}: {e}")
print("=" * 60)

sys.exit(0 if failed == 0 else 1)
