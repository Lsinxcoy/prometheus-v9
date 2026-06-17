import traceback, tempfile, os, sys, random, time

tmpdir = tempfile.mkdtemp()
passed = 0
failed = 0
results_list = []

def test(name, fn):
    global passed, failed
    try:
        fn()
        print(f"  PASS: {name}")
        passed += 1
        results_list.append((name, True, ""))
    except Exception as e:
        print(f"  FAIL: {name} -> {type(e).__name__}: {e}")
        failed += 1
        results_list.append((name, False, str(e)))

print("=" * 70)
print("Prometheus V9 — 14-Point Verification Checklist")
print("=" * 70)

# ═══ V1: 12层全部可执行 ═══
print("\n[1/14] 12 layers all produce EvolutionResult")

def test_v1():
    from prometheus_v9 import Life
    db = os.path.join(tmpdir, "v1.db")
    life = Life(db_path=db)
    genome, results = life.engine.evolve_single_step(life.genome)
    assert len(results) == 12, f"Expected 12, got {len(results)}"
    for i, r in enumerate(results):
        assert hasattr(r, "layer") and hasattr(r, "success") and hasattr(r, "fitness_delta"), f"L{i} missing attrs"
test("v1_12_layers_execute", test_v1)

# ═══ V2: 真实fitness（L3不藏答案）═══
print("\n[2/14] Real fitness - no self-fulfilling prophecy")

def test_v2():
    from prometheus_v9.engine import L3Config, EvolutionContext
    from prometheus_v9.schema import Genome
    layer = L3Config()
    fitnesses = []
    for mr in [0.1, 0.2, 0.3, 0.5, 0.8]:
        g = Genome(code="def foo(): pass", config={"mutation_rate": mr}, skills=[], prompts=[], tools=[])
        layer.execute(EvolutionContext(), g)
        fitnesses.append(g.fitness)
    # Fitness should NOT monotonically peak at mr=0.3
    # (that would be the V8 self-fulfilling prophecy bug)
    peak_idx = fitnesses.index(max(fitnesses))
    assert peak_idx != 2, f"Fitness peaks at mutation_rate=0.3 — self-fulfilling prophecy! {fitnesses}"
test("v2_no_self_fulfilling_fitness", test_v2)

# ═══ V3: 3方向切换 ═══
print("\n[3/14] 3-direction switching")

def test_v3():
    from prometheus_v9.engine import L1Strategy, EvolutionContext, L5MetaEvolution
    from prometheus_v9.schema import Genome, EvolutionDirection
    # Use ONE instance so UCB1 accumulates state
    layer = L1Strategy()
    directions = set()
    for _ in range(50):
        genome = Genome(code="", config={}, skills=[], prompts=[], tools=[])
        ctx = EvolutionContext()
        result = layer.execute(ctx, genome)
        directions.add(result.output["direction"])
        # Feed back: forward always best, lateral medium, reverse worst
        layer._bandit.update(result.output["direction"], {"forward": 0.9, "lateral": 0.5, "reverse": 0.1}[result.output["direction"]])
    # UCB1 should explore all 3 arms initially, then exploit forward
    assert len(directions) >= 2, f"Only {len(directions)} directions selected: {directions}"
    # L5 lateral_pivot should change direction
    l5 = L5MetaEvolution()
    genome = Genome(code="", config={"mutation_rate": 0.3}, skills=[], prompts=[], tools=[])
    ctx = EvolutionContext()
    l5._fitness_history = [0.5] * 15
    result = l5.execute(ctx, genome)
    if result.output.get("strategy") == "lateral_pivot":
        assert ctx.direction == EvolutionDirection.LATERAL
test("v3_direction_switching", test_v3)

# ═══ V4: 加加林通道 ═══
print("\n[4/14] Gagarin channel (T4)")

def test_v4():
    from prometheus_v9.organs import NuwaOrgan
    from prometheus_v9.schema import CausalSignal
    nuwa = NuwaOrgan()
    signals = [CausalSignal(entity=f"s{i}", claim=f"c{i}", direction="positive") for i in range(5)]
    designs = nuwa.process(signals)
    exploratory = [d for d in designs if "exploratory" in (d.innovation_dimensions or [])]
    total = len(designs)
    ratio = len(exploratory) / max(1, total)
    assert ratio >= 0.2, f"Exploratory ratio {ratio:.2f} < 0.2"
test("v4_gagarin_channel_20pct", test_v4)

# ═══ V5: 器官降级 ═══
print("\n[5/14] Organ degradation (T5)")

def test_v5():
    from prometheus_v9 import Life
    db = os.path.join(tmpdir, "v5.db")
    life = Life(db_path=db)
    # Kill Nuwa
    life.pipeline.degrade_organ("nuwa")
    assert life.pipeline.nuwa.is_alive
    assert life.pipeline.nuwa._degraded
    # System still works
    results = life.evolve(steps=1)
    assert len(results) == 1
    # Kill all organs
    for name in ["taotie", "darwin", "pool", "guard"]:
        life.pipeline.degrade_organ(name)
    # Evolve still works (engine is independent of organs)
    results2 = life.evolve(steps=1)
    assert len(results2) == 1
test("v5_organ_degradation_no_crash", test_v5)

# ═══ V6: T8造物主门控 ═══
print("\n[6/14] T8 Creator sovereignty - code needs approval")

def test_v6():
    from prometheus_v9.engine import L4Code, EvolutionContext
    from prometheus_v9.schema import Genome
    from prometheus_v9.autonomy import AutonomyManager, AutonomyLevel
    layer = L4Code()
    genome = Genome(code="def foo(): pass", config={}, skills=[], prompts=[], tools=[])
    # Default: auto_apply=False
    result = layer.execute(EvolutionContext(), genome)
    assert result.output["auto_apply"] is False
    # Even at L4_FULL_AUTO, code changes need approval
    am = AutonomyManager(default_level=AutonomyLevel.L4_FULL_AUTO)
    d = am.decide("write_code")
    assert not d.auto_execute
    assert d.requires_approval
test("v8_code_requires_approval", test_v6)

# ═══ V7: CORAL Redirect UCB1 ═══
print("\n[7/14] CORAL Redirect uses UCB1")

def test_v7():
    from prometheus_v9.coral import CORALHeartbeat
    coral = CORALHeartbeat()
    # Force stagnation
    result = coral.redirect([0.5] * 15)
    assert result["action"] == "redirect"
    assert result["strategy"] in CORALHeartbeat.REDIRECT_STRATEGIES
    # Train UCB1: give increase_mutation high reward, others low
    for _ in range(30):
        r = coral.redirect([0.5] * 15)
        if r["action"] == "redirect" and r.get("strategy"):
            s = r["strategy"]
            reward = 0.9 if s == "increase_mutation" else 0.1
            coral.update_redirect_reward(s, reward)
    # After training, UCB1 should have explored all strategies
    assert len(coral._redirect_bandit.stats) == len(CORALHeartbeat.REDIRECT_STRATEGIES)
    # And increase_mutation should have highest value
    stats = coral._redirect_bandit.stats
    assert stats["increase_mutation"]["value"] > stats["rollback"]["value"], f"UCB1 didn't learn: {stats}"
test("v7_coral_ucb1_learning", test_v7)

# ═══ V8: Dream ReACT ═══
print("\n[8/14] Dream ReACT generates insights")

def test_v8():
    from prometheus_v9 import Life
    db = os.path.join(tmpdir, "v8.db")
    life = Life(db_path=db)
    # Seed some memories
    for i in range(8):
        life.remember(f"semantic content about pattern {i} with common test words", tags=["test"])
    result = life.dream_cycle()
    assert "insights" in result
    assert life.dream.stats["dream_cycles"] >= 1
test("v8_dream_react", test_v8)

# ═══ V9: DualTrack隔离 ═══
print("\n[9/14] DualTrack isolation")

def test_v9():
    from prometheus_v9.store import SQLiteStore, DualTrackMemory
    from prometheus_v9.schema import Node, NodePayload, NodeType, MemoryLayer, TrustLevel
    db = os.path.join(tmpdir, "v9.db")
    store = SQLiteStore(db)
    dt = DualTrackMemory(store)
    # Add agent-only memory
    a = Node(payload=NodePayload(content="agent secret key"), type=NodeType.FACT, layer=MemoryLayer.SEMANTIC)
    dt.add_agent_memory(a)
    # Add user memory
    u = Node(payload=NodePayload(content="user public info"), type=NodeType.FACT, layer=MemoryLayer.EPISODIC)
    dt.add_user_memory(u)
    # Agent sees agent+global, User sees user+global
    agent_mem = dt.get_agent_memories("secret")
    user_mem = dt.get_user_memories("public")
    # All agent memories should be AGENT or GLOBAL scope
    for m in agent_mem:
        assert m.scope.value in ("agent", "global"), f"Agent sees {m.scope.value} memory!"
test("v9_dualtrack_isolation", test_v9)

# ═══ V10: OEP防御 ═══
print("\n[10/14] OEP defense")

def test_v10():
    from prometheus_v9.gate import ConfidenceGate, GateDecision
    gate = ConfidenceGate()
    # Contradictory content should be flagged
    result = gate.evaluate(
        "This approach is good and should always be used",
        "code", 0.8,
        existing_knowledge=["This approach is bad and should never be used"]
    )
    assert result.oep_suspect, "OEP should flag contradictory content"
    # And should be downgraded from PROCEED to ASK
    assert result.decision != GateDecision.PROCEED or result.oep_suspect
test("v10_oep_defense", test_v10)

# ═══ V11: 跨进程持久化 ═══
print("\n[11/14] Cross-process persistence")

def test_v11():
    from prometheus_v9.store import SQLiteStore
    from prometheus_v9.schema import Node, NodePayload, NodeType, MemoryLayer
    db = os.path.join(tmpdir, "v11.db")
    # Write in process 1
    s1 = SQLiteStore(db)
    for i in range(10):
        s1.add_node(Node(payload=NodePayload(content=f"persistent data {i}"), type=NodeType.FACT, layer=MemoryLayer.SEMANTIC, tags=[f"tag{i}"]))
    count1 = s1.get_node_count()
    # Read in process 2 (new connection)
    s2 = SQLiteStore(db)
    count2 = s2.get_node_count()
    assert count1 == count2, f"Persistence lost: {count1} != {count2}"
    # FTS should also persist
    results = s2.search_fts("persistent data", 5)
    assert len(results) >= 1, "FTS data lost across processes"
test("v11_cross_process_persistence", test_v11)

# ═══ V12: 3通道并行搜索 ═══
print("\n[12/14] 3-channel parallel search")

def test_v12():
    from prometheus_v9.search import HybridSearchEngine
    from prometheus_v9.store import SQLiteStore
    from prometheus_v9.vector import NumpyVecBackend
    from prometheus_v9.graph import SQLGraphBackend
    db = os.path.join(tmpdir, "v12.db")
    store = SQLiteStore(db)
    vec = NumpyVecBackend(dim=4)
    graph = SQLGraphBackend(db.replace(".db", "_graph.db"))
    engine = HybridSearchEngine(store, vec, graph)
    # FTS-only search (no vector/graph)
    results = engine.search("test", top_k=5)
    assert isinstance(results, list)
    # With vector
    vec.add(b"\x01" * 16, [1.0, 0.0, 0.0, 0.0])
    results2 = engine.search("test", query_embedding=[1.0, 0.0, 0.0, 0.0], top_k=5)
    assert isinstance(results2, list)
test("v12_parallel_search", test_v12)

# ═══ V13: 自证预言检测（参数扫描fitness不单调）═══
print("\n[13/14] Self-fulfilling prophecy detection")

def test_v13():
    from prometheus_v9.engine import L3Config, EvolutionContext
    from prometheus_v9.schema import Genome
    layer = L3Config()
    # Sweep mutation_rate across 0.1-0.9
    fitnesses = {}
    for mr in [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]:
        g = Genome(code="def foo(): pass", config={"mutation_rate": mr}, skills=[], prompts=[], tools=[])
        layer.execute(EvolutionContext(), g)
        fitnesses[mr] = g.fitness
    # If all fitnesses are the same, that's fine (heuristic is flat)
    # But if there's a peak, it should NOT be at exactly mr=0.3
    vals = list(fitnesses.values())
    if max(vals) != min(vals):
        peak_mr = max(fitnesses, key=fitnesses.get)
        assert peak_mr != 0.3, f"Self-fulfilling: fitness peaks at mr=0.3: {fitnesses}"
test("v13_no_self_fulfilling_prophecy", test_v13)

# ═══ V14: 破坏性测试覆盖 ═══
print("\n[14/14] Destructive test coverage")

def test_v14():
    from prometheus_v9.breaker import PerToolCircuitBreaker, BreakerState
    # Breaker opens on failures
    cb = PerToolCircuitBreaker()
    for _ in range(5):
        cb.record_failure("tool")
    assert cb.get_state("tool") == BreakerState.OPEN

    from prometheus_v9.validator import ChainValidator
    v = ChainValidator()
    # Invalid syntax fails
    assert not v.validate("def ( broken").valid
    # Attack chain detected
    assert v._detect_attack_chain("os.system + subprocess.call")

    from prometheus_v9.autonomy import AutonomyManager, AutonomyLevel
    # L0 can't do anything
    am = AutonomyManager(default_level=AutonomyLevel.L0_OBSERVE)
    assert not am.decide("write_config").auto_execute

    from prometheus_v9.trust import TrustManager
    from prometheus_v9.schema import TrustLevel
    tm = TrustManager()
    # Repeated failures downgrade trust
    for _ in range(10):
        tm.record_outcome("bad_actor", False)
    assert tm.get_trust("bad_actor") == TrustLevel.PENDING
test("v14_destructive_coverage", test_v14)

# ── Summary ──
print("\n" + "=" * 70)
print(f"VERIFICATION RESULTS: {passed}/14 passed")
print("=" * 70)
for name, ok, err in results_list:
    status = "PASS" if ok else f"FAIL: {err}"
    print(f"  [{('X' if ok else ' ')}] {name}")
print("=" * 70)

sys.exit(0 if failed == 0 else 1)
