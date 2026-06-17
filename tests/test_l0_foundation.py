"""Tests for L0 Foundation: schema, config, events, utils."""
import time
from prometheus_v9.schema import (
    Node, NodePayload, NodeType, Edge, EdgeType, MemoryLayer,
    MemoryScope, TrustLevel, EvolutionDirection, Genome,
    CausalSignal, RawDesign, FitnessReport, ReflectionNote, create_insight_node,
)
from prometheus_v9.config import PrometheusConfig
from prometheus_v9.events import EventBus
from prometheus_v9.utils import uuidv7, deterministic_rowid, compute_entropy, jaccard_similarity, compute_fingerprint


class TestSchema:
    def test_node_creation(self):
        n = Node(payload=NodePayload(content="hello"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC)
        assert n.type == NodeType.NOTE
        assert n.layer == MemoryLayer.EPISODIC
        assert n.importance == 0.5
        assert len(n.id) == 16

    def test_node_types_count(self):
        assert len(NodeType) >= 15

    def test_edge_types_count(self):
        assert len(EdgeType) >= 13

    def test_memory_layers(self):
        assert MemoryLayer.SKILL.value == "skill"
        assert MemoryLayer.SEMANTIC.value == "semantic"
        assert MemoryLayer.EPISODIC.value == "episodic"

    def test_genome(self):
        g = Genome(code="def foo(): pass", config={"mutation_rate": 0.3}, skills=["search"], prompts=["test"], tools=["web"])
        assert g.fitness == 0.0
        assert g.generation == 0
        assert "search" in g.skills

    def test_causal_signal(self):
        s = CausalSignal(entity="test", claim="works", direction="positive")
        assert s.entity == "test"

    def test_raw_design(self):
        d = RawDesign(design_type="skill", inputs=["a"], outputs=["b"])
        assert d.design_type == "skill"

    def test_fitness_report(self):
        r = FitnessReport(experiment_id="e1", canary_score=0.5, evolved_score=0.7, verdict="survived")
        assert r.verdict == "survived"

    def test_reflection_note(self):
        n = ReflectionNote(task="test", outcome="success", insights=["learned"])
        assert n.outcome == "success"

    def test_create_insight_node(self):
        n = create_insight_node("test insight", 0.8)
        assert n.type == NodeType.INSIGHT
        assert n.importance == 0.8

    def test_trust_levels(self):
        assert TrustLevel.PENDING.value == "pending"
        assert TrustLevel.HIGH_SIGNAL.value == "high_signal"
        assert TrustLevel.VERIFIED.value == "verified"

    def test_evolution_directions(self):
        assert EvolutionDirection.FORWARD.value == "forward"
        assert EvolutionDirection.LATERAL.value == "lateral"
        assert EvolutionDirection.REVERSE.value == "reverse"


class TestConfig:
    def test_default_config(self):
        c = PrometheusConfig()
        assert c.vector_dim == 128
        assert c.exploratory_ratio == 0.2

    def test_stagnation_threshold(self):
        c = PrometheusConfig(stagnation_threshold=15)
        assert c.stagnation_threshold == 15


class TestEvents:
    def test_event_bus_pubsub(self):
        bus = EventBus()
        received = []
        bus.subscribe("test_topic", lambda e: received.append(e))
        bus.publish("test_topic", {"key": "value"}, source="test")
        assert len(received) == 1
        assert received[0].payload["key"] == "value"

    def test_event_bus_history(self):
        bus = EventBus()
        bus.publish("topic", {"a": 1}, source="s1")
        bus.publish("topic", {"b": 2}, source="s2")
        history = bus.get_history("topic")
        assert len(history) == 2


class TestUtils:
    def test_uuidv7_unique(self):
        ids = [uuidv7() for _ in range(100)]
        assert len(set(ids)) == 100

    def test_deterministic_rowid(self):
        nid = b"\x01\x02" * 8
        r1 = deterministic_rowid(nid)
        r2 = deterministic_rowid(nid)
        assert r1 == r2  # Same input → same output

    def test_compute_entropy(self):
        # Uniform distribution = max entropy
        probs = [0.25, 0.25, 0.25, 0.25]
        e = compute_entropy(probs)
        assert e > 1.0  # ~2.0 for 4 equally likely outcomes
        # Degenerate = 0 entropy
        assert compute_entropy([1.0]) == 0.0

    def test_jaccard_similarity(self):
        assert jaccard_similarity({"a", "b", "c"}, {"a", "b", "c"}) == 1.0
        assert jaccard_similarity({"a"}, {"b"}) == 0.0
        assert 0 < jaccard_similarity({"a", "b"}, {"b", "c"}) < 1.0

    def test_compute_fingerprint(self):
        fp1 = compute_fingerprint("def foo(): pass")
        fp2 = compute_fingerprint("def foo(): pass")
        fp3 = compute_fingerprint("def bar(): pass")
        assert fp1 == fp2
        assert fp1 != fp3
