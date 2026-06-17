import traceback, tempfile, os

tmpdir = tempfile.mkdtemp()
passed = 0
failed = 0

def test(name, fn):
    global passed, failed
    try:
        fn()
        print(f"  PASS: {name}")
        passed += 1
    except Exception as e:
        print(f"  FAIL: {name} -> {type(e).__name__}: {e}")
        failed += 1

print("=" * 60)
print("New Modules Import + Functionality Test")
print("=" * 60)

# ── Agents ──
print("\n--- Agents ---")

def test_agent_descriptor():
    from prometheus_v9.agents import AgentDescriptor, AgentRegistry, AgentRole, AgentState
    a = AgentDescriptor(name="test", role=AgentRole.WORKER, capabilities=["code"])
    assert a.is_available
    assert a.can_handle("code")
    reg = AgentRegistry()
    reg.register(a)
    found = reg.find_by_capability("code")
    assert len(found) == 1
test("agent_descriptor_registry", test_agent_descriptor)

# ── Adapters ──
print("\n--- Adapters ---")

def test_orchestrator():
    from prometheus_v9.adapters import Orchestrator, Worker, SubTask
    orch = Orchestrator()
    w = Worker(id="w1", name="worker1", capabilities=["general"])
    orch.register_worker(w)
    subtasks = orch.decompose_task("test task", "parallel_divide", 3)
    assert len(subtasks) == 3
test("orchestrator_decompose", test_orchestrator)

def test_evo_bus():
    from prometheus_v9.adapters import EVOBus, BusMessage, AgentInfo
    bus = EVOBus()
    assert bus.backend == "inmemory"  # No Redis on this machine
    received = []
    bus.subscribe("test", lambda m: received.append(m))
    bus.publish("test", {"key": "value"}, sender="test_sender")
    assert len(received) == 1
    assert received[0].payload["key"] == "value"
test("evo_bus_inmemory", test_evo_bus)

def test_hermes_llm():
    from prometheus_v9.adapters import HermesLLMAdapter, LLMConfig
    adapter = HermesLLMAdapter()  # No API key → heuristic mode
    assert not adapter.has_real_llm
    result = adapter.generate("test prompt", heuristic_fn=lambda p: "heuristic response")
    assert result == "heuristic response"
test("hermes_llm_heuristic", test_hermes_llm)

def test_hermes_plugin():
    from prometheus_v9.adapters import HermesPluginAdapter
    adapter = HermesPluginAdapter()
    status = adapter.status()
    assert status["status"] == "not_initialized"
test("hermes_plugin", test_hermes_plugin)

# ── Core Cognitive ──
print("\n--- Core Cognitive ---")

def test_daily_learning():
    from prometheus_v9.daily_learning import DailyLearningCycle
    dl = DailyLearningCycle()
    lr = dl.run_cycle("test_topic", "test content about machine learning")
    assert lr.learned
    assert lr.score > 0
test("daily_learning_cycle", test_daily_learning)

def test_metabolism():
    from prometheus_v9.metabolism import MetabolismEngine, TriageDecision
    from prometheus_v9.schema import Node, NodePayload, NodeType, MemoryLayer
    me = MetabolismEngine()
    # High importance node → KEEP
    n1 = Node(payload=NodePayload(content="important"), type=NodeType.FACT, layer=MemoryLayer.SEMANTIC, importance=0.9)
    r1 = me.triage(n1)
    assert r1.decision in (TriageDecision.KEEP, TriageDecision.PROMOTE)
    # Low importance, rarely accessed → DELETE or ARCHIVE
    n2 = Node(payload=NodePayload(content="unimportant"), type=NodeType.FACT, layer=MemoryLayer.EPISODIC, importance=0.05)
    r2 = me.triage(n2)
    assert r2.decision in (TriageDecision.DELETE, TriageDecision.ARCHIVE, TriageDecision.DECAY)
test("metabolism_triage", test_metabolism)

def test_goal_system():
    from prometheus_v9.goal_system import GoalSystem, GoalState
    gs = GoalSystem()
    g = gs.create_goal("test goal", fitness_target=0.8)
    assert g.state == GoalState.PENDING
    gs.activate_goal(g.id)
    assert g.state == GoalState.ACTIVE
    gs.update_progress(g.id, 1.0)
    assert g.state == GoalState.COMPLETED
test("goal_system_lifecycle", test_goal_system)

def test_reasoning_budget():
    from prometheus_v9.reasoning_budget import ReasoningBudget
    rb = ReasoningBudget(tokens=100, time_seconds=10, max_steps=5)
    assert not rb.is_exhausted
    rb.consume_tokens(50)
    rb.step()
    rb.step()
    assert rb.state.steps_taken == 2
    # Exhaust it
    for _ in range(10):
        rb.step()
    assert rb.is_exhausted
test("reasoning_budget", test_reasoning_budget)

def test_curiosity():
    from prometheus_v9.curiosity import CuriosityQueue
    cq = CuriosityQueue()
    cq.add("How does X work?", priority=3, source="gap")
    cq.add("What if Y?", priority=8, source="gagarin")
    item = cq.pop()
    assert item is not None
    assert item.question == "How does X work?"  # Higher priority
test("curiosity_queue", test_curiosity)

# ── Evolution Enhancement ──
print("\n--- Evolution Enhancement ---")

def test_harness():
    from prometheus_v9.harness import EvolutionHarness, HarnessAction
    from prometheus_v9.schema import Genome
    h = EvolutionHarness()
    g = Genome(code="", config={"mutation_rate": 0.3}, skills=[], prompts=[], tools=[])
    # Analyze with low-impact layer
    results = [{"layer_name": "L5", "fitness_delta": -0.1}]
    proposal = h.analyze(results)
    assert proposal is not None
test("harness_analysis", test_harness)

def test_evolution_loop():
    from prometheus_v9.evolution_loop import EvolutionLoop
    from prometheus_v9.schema import Genome
    loop = EvolutionLoop(max_generations=5, max_stagnation=3)
    g = Genome(code="", config={"mutation_rate": 0.3}, skills=[], prompts=[], tools=[])
    results = loop.run(g, generations=3)
    assert len(results) == 3
test("evolution_loop", test_evolution_loop)

def test_checkpoint():
    from prometheus_v9.checkpoint import CheckpointManager
    from prometheus_v9.schema import Genome
    cp = CheckpointManager(checkpoint_dir=os.path.join(tmpdir, "cp"))
    g = Genome(code="def foo(): pass", config={"rate": 0.5}, skills=[], prompts=[], tools=[])
    g.fitness = 0.8
    cp_id = cp.save(g, generation=1)
    restored = cp.restore(cp_id)
    assert restored is not None
    assert restored.genome.fitness == 0.8
test("checkpoint_save_restore", test_checkpoint)

def test_heartbeat():
    from prometheus_v9.heartbeat import HeartbeatMonitor
    hm = HeartbeatMonitor()
    report = hm.check_health()
    assert 0 <= report.overall_score <= 1.0
test("heartbeat_monitor", test_heartbeat)

def test_anomaly():
    from prometheus_v9.anomaly import AnomalyDetector
    ad = AnomalyDetector()
    # Normal values
    for i in range(20):
        ad.record_metric("fitness", 0.5 + (i * 0.001))
    # Anomalous spike
    anomaly = ad.record_metric("fitness", 5.0)
    assert anomaly is not None
    assert anomaly.type == "z_score"
test("anomaly_detection", test_anomaly)

def test_knowledge():
    from prometheus_v9.knowledge import KnowledgeLayer
    kl = KnowledgeLayer()
    gaps = kl.detect_gaps()
    assert isinstance(gaps, list)
test("knowledge_gap_detection", test_knowledge)

def test_versioned_resource():
    from prometheus_v9.versioned_resource import VersionedResource
    from prometheus_v9.schema import Genome
    vr = VersionedResource()
    g = Genome(code="", config={"rate": 0.3}, skills=[], prompts=[], tools=[])
    g.fitness = 0.5
    vr.commit(g, "initial")
    g.fitness = 0.7
    vr.commit(g, "improved")
    best = vr.best
    assert best is not None
    assert best.fitness == 0.7
test("versioned_resource", test_versioned_resource)

def test_crossover():
    from prometheus_v9.crossover import CrossoverOperator
    from prometheus_v9.schema import Genome
    co = CrossoverOperator()
    p1 = Genome(code="a", config={"rate": 0.3}, skills=[], prompts=[], tools=[])
    p2 = Genome(code="b", config={"rate": 0.7}, skills=[], prompts=[], tools=[])
    child = co.blend_crossover(p1, p2, alpha=0.5)
    assert 0.3 <= child.config["rate"] <= 0.7
test("crossover_blend", test_crossover)

def test_guided():
    from prometheus_v9.guided import GuidedEvolution
    from prometheus_v9.schema import Genome
    ge = GuidedEvolution(target_value=1.0)
    g = Genome(code="", config={"rate": 0.3}, skills=[], prompts=[], tools=[])
    g.fitness = 0.5
    child = ge.guided_mutate(g, current_fitness=0.5, best_fitness=0.7)
    assert child.config["rate"] != 0.3  # Should be mutated
test("guided_evolution", test_guided)

def test_safe_harbor():
    from prometheus_v9.safe_harbor import SafeHarbor
    from prometheus_v9.schema import Genome
    sh = SafeHarbor()
    g = Genome(code="", config={}, skills=[], prompts=[], tools=[])
    g.fitness = 0.8
    sh.anchor(g, "initial")
    # Fitness crash
    g2 = Genome(code="", config={}, skills=[], prompts=[], tools=[])
    g2.fitness = 0.2
    restored = sh.check_and_rollback(g2)
    assert restored is not None
    assert restored.fitness == 0.8
test("safe_harbor_rollback", test_safe_harbor)

def test_parallel():
    from prometheus_v9.parallel import ParallelEvolution
    pe = ParallelEvolution(population_size=3)
    assert pe._population_size == 3
test("parallel_evolution", test_parallel)

def test_compression():
    from prometheus_v9.compression import MemoryCompressor
    mc = MemoryCompressor()
    stats = mc.compress(nodes=[])
    assert isinstance(stats, dict)
test("compression_init", test_compression)

def test_evolution_memory():
    from prometheus_v9.evolution_memory import EvolutionMemory
    em = EvolutionMemory()
    em.record(gen=1, layer=0, strategy="forward", fitness_before=0.5, fitness_after=0.6)
    em.record(gen=2, layer=0, strategy="forward", fitness_before=0.6, fitness_after=0.55)
    best = em.get_best_strategies(3)
    assert len(best) > 0
test("evolution_memory", test_evolution_memory)

print("\n" + "=" * 60)
print(f"NEW MODULES: {passed} passed, {failed} failed")
print("=" * 60)
