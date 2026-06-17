import traceback, tempfile, os, sys

tmpdir = tempfile.mkdtemp()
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
        print(f"  FAIL: {name} -> {type(e).__name__}: {e}")
        failed += 1
        errors.append((name, traceback.format_exc()))

print("=" * 60)
print("Prometheus V9 Round 2 Diagnostics")
print("=" * 60)

# ── Test all 16 previously-failing tests ──
print("\n--- Previously Failing ---")

def test_schema_node():
    from prometheus_v9.schema import Node, NodePayload, NodeType, MemoryLayer
    n = Node(payload=NodePayload(content="hello"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC)
    assert n.type == NodeType.NOTE
test("schema_node_note_type", test_schema_node)

def test_utils_uuidv7():
    from prometheus_v9.utils import uuidv7
    ids = [uuidv7() for _ in range(100)]
    assert len(set(ids)) == 100
test("utils_uuidv7_unique", test_utils_uuidv7)

def test_events_pubsub():
    from prometheus_v9.events import EventBus
    bus = EventBus()
    received = []
    bus.subscribe("test_topic", lambda e: received.append(e))
    bus.publish("test_topic", {"key": "value"}, source="test")
    assert len(received) == 1
    assert received[0].payload["key"] == "value"  # payload not data
test("events_pubsub_payload", test_events_pubsub)

def test_store_crud():
    from prometheus_v9.store import SQLiteStore
    from prometheus_v9.schema import Node, NodePayload, NodeType, MemoryLayer
    db = os.path.join(tmpdir, "r2_test1.db")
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
    db = os.path.join(tmpdir, "r2_test2.db")
    store = SQLiteStore(db)
    store.add_node(Node(payload=NodePayload(content="machine learning algorithms"), type=NodeType.NOTE, layer=MemoryLayer.SEMANTIC))
    store.add_node(Node(payload=NodePayload(content="cooking recipes"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC))
    results = store.search_fts("machine learning", 5)
    assert len(results) >= 1
test("store_fts_search", test_store_fts)

def test_store_persistence():
    from prometheus_v9.store import SQLiteStore
    from prometheus_v9.schema import Node, NodePayload, NodeType, MemoryLayer
    db = os.path.join(tmpdir, "r2_test3.db")
    s1 = SQLiteStore(db)
    s1.add_node(Node(payload=NodePayload(content="persistent"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC))
    s2 = SQLiteStore(db)
    assert s2.get_node_count() >= 1
test("store_persistence", test_store_persistence)

def test_dualtrack():
    from prometheus_v9.store import SQLiteStore, DualTrackMemory
    from prometheus_v9.schema import Node, NodePayload, NodeType, MemoryLayer, TrustLevel
    db = os.path.join(tmpdir, "r2_test4.db")
    store = SQLiteStore(db)
    dt = DualTrackMemory(store)
    agent_node = Node(payload=NodePayload(content="agent secret"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC)
    nid = dt.add_agent_memory(agent_node)
    assert not dt.bridge_to_user(nid)
    node2 = Node(payload=NodePayload(content="verified"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC, trust_level=TrustLevel.HIGH_SIGNAL)
    nid2 = dt.add_agent_memory(node2)
    assert dt.bridge_to_user(nid2)
test("dualtrack_isolation_bridge", test_dualtrack)

def test_thompson():
    from prometheus_v9.layer_infra import ThompsonSampling
    ts = ThompsonSampling(param_names=["rate"], values={"rate": [0.1, 0.3, 0.5, 0.8]})
    for _ in range(100):
        val = ts.sample("rate")
        ts.update("rate", val == 0.3)
    samples = [ts.sample("rate") for _ in range(50)]
    count_03 = sum(1 for s in samples if s == 0.3)
    assert count_03 > 10
test("thompson_sampling_learns", test_thompson)

def test_l5_meta():
    from prometheus_v9.engine import L5MetaEvolution, EvolutionContext
    from prometheus_v9.schema import Genome
    layer = L5MetaEvolution()
    genome = Genome(code="", config={"mutation_rate": 0.3}, skills=[], prompts=[], tools=[])
    layer._fitness_history = [0.5] * 15
    result = layer.execute(EvolutionContext(), genome)
    assert result.output["stagnant"]
    assert result.output["strategy"] in L5MetaEvolution.STRATEGIES
test("l5_meta_ucb1", test_l5_meta)

def test_causal_signal():
    from prometheus_v9.schema import CausalSignal
    s = CausalSignal(entity="test", claim="works", direction="positive")
    assert s.direction == "positive"
test("causal_signal_direction", test_causal_signal)

def test_validator():
    from prometheus_v9.validator import ChainValidator
    v = ChainValidator()
    r = v.validate("def foo():\n    return 42\n")
    assert r.valid
    assert r.dimensions["syntax"] == 1.0
test("validator_syntax", test_validator)

def test_safety_manager():
    from prometheus_v9.manager import SafetyManager
    sm = SafetyManager()
    r = sm.check("safe_tool", "def foo(): pass", confidence=0.9)
    assert r["allowed"]
test("safety_manager_check", test_safety_manager)

def test_life_init():
    from prometheus_v9 import Life
    db = os.path.join(tmpdir, "r2_life1.db")
    life = Life(db_path=db)
    assert life.store is not None
    assert life.engine is not None
test("life_init", test_life_init)

def test_life_evolve():
    from prometheus_v9 import Life
    db = os.path.join(tmpdir, "r2_life2.db")
    life = Life(db_path=db)
    results = life.evolve(steps=2)
    assert len(results) == 2
test("life_evolve", test_life_evolve)

def test_life_remember():
    from prometheus_v9 import Life
    db = os.path.join(tmpdir, "r2_life3.db")
    life = Life(db_path=db)
    nid = life.remember("test memory", tags=["test"])
    assert nid is not None
    results = life.recall("test memory")
    assert len(results) >= 1
test("life_remember_recall", test_life_remember)

def test_life_status():
    from prometheus_v9 import Life
    db = os.path.join(tmpdir, "r2_life4.db")
    life = Life(db_path=db)
    s = life.status()
    assert s["version"] == "9.0.0"
    assert s["evolution_layers"] == 12
test("life_status", test_life_status)

print("\n" + "=" * 60)
print(f"Results: {passed} passed, {failed} failed, {passed + failed} total")
if errors:
    print("\nDetailed failures:")
    for name, tb in errors:
        print(f"\n--- {name} ---")
        print(tb[-500:])
print("=" * 60)
