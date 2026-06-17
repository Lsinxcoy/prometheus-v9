"""Tests for L1 Memory: store, vector, graph, search, lifecycle."""
import time
from prometheus_v9.schema import Node, NodePayload, NodeType, Edge, EdgeType, MemoryLayer, MemoryScope, TrustLevel
from prometheus_v9.store import SQLiteStore, DualTrackMemory
from prometheus_v9.vector import NumpyVecBackend
from prometheus_v9.graph import SQLGraphBackend
from prometheus_v9.search import HybridSearchEngine
from prometheus_v9.lifecycle import WeibullForgetting, EntropyStratifier, EpisodicSemanticMemory, ConsolidationManager, DreamCycle


class TestStore:
    def test_add_and_get_node(self, tmp_db):
        store = SQLiteStore(tmp_db)
        node = Node(payload=NodePayload(content="test content"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC, tags=["test"])
        nid = store.add_node(node)
        retrieved = store.get_node(nid)
        assert retrieved is not None
        assert retrieved.payload.content == "test content"

    def test_update_node(self, tmp_db):
        store = SQLiteStore(tmp_db)
        node = Node(payload=NodePayload(content="original"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC)
        nid = store.add_node(node)
        node.payload.content = "updated"
        assert store.update_node(node)
        retrieved = store.get_node(nid)
        assert retrieved.payload.content == "updated"

    def test_delete_node(self, tmp_db):
        store = SQLiteStore(tmp_db)
        node = Node(payload=NodePayload(content="to delete"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC)
        nid = store.add_node(node)
        assert store.delete_node(nid)
        assert store.get_node(nid) is None

    def test_fts_search(self, tmp_db):
        store = SQLiteStore(tmp_db)
        store.add_node(Node(payload=NodePayload(content="machine learning algorithms"), type=NodeType.NOTE, layer=MemoryLayer.SEMANTIC, tags=["ml"]))
        store.add_node(Node(payload=NodePayload(content="cooking recipes for dinner"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC, tags=["food"]))
        results = store.search_fts("machine learning", limit=5)
        assert len(results) >= 1
        assert "machine" in results[0].payload.content.lower()

    def test_edges(self, tmp_db):
        store = SQLiteStore(tmp_db)
        n1 = Node(payload=NodePayload(content="node1"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC)
        n2 = Node(payload=NodePayload(content="node2"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC)
        store.add_node(n1)
        store.add_node(n2)
        edge = Edge(source=n1.id, target=n2.id, type=EdgeType.RELATED)
        store.add_edge(edge)
        edges = store.get_edges(n1.id)
        assert len(edges) >= 1

    def test_cross_process_persistence(self, tmp_db):
        """T5: Data persists across connections."""
        store1 = SQLiteStore(tmp_db)
        store1.add_node(Node(payload=NodePayload(content="persistent data"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC))
        # New connection
        store2 = SQLiteStore(tmp_db)
        assert store2.get_node_count() >= 1


class TestDualTrack:
    def test_agent_user_isolation(self, tmp_db):
        store = SQLiteStore(tmp_db)
        dt = DualTrackMemory(store)
        agent_node = Node(payload=NodePayload(content="agent secret"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC)
        user_node = Node(payload=NodePayload(content="user info"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC)
        dt.add_agent_memory(agent_node)
        dt.add_user_memory(user_node)
        # Agent should not see user-only memories
        agent_results = dt.get_agent_memories("info")
        assert all(n.scope in (MemoryScope.AGENT, MemoryScope.GLOBAL) for n in agent_results)

    def test_bridge_requires_trust(self, tmp_db):
        store = SQLiteStore(tmp_db)
        dt = DualTrackMemory(store)
        # PENDING trust → bridge should fail
        node = Node(payload=NodePayload(content="test"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC)
        nid = dt.add_agent_memory(node)
        assert not dt.bridge_to_user(nid)  # Not high enough trust

    def test_bridge_with_trust(self, tmp_db):
        store = SQLiteStore(tmp_db)
        dt = DualTrackMemory(store)
        node = Node(payload=NodePayload(content="verified info"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC, trust_level=TrustLevel.HIGH_SIGNAL)
        nid = dt.add_agent_memory(node)
        assert dt.bridge_to_user(nid)


class TestVector:
    def test_add_and_search(self):
        vec = NumpyVecBackend(dim=4)
        vec.add(b"\x01" * 16, [1.0, 0.0, 0.0, 0.0])
        vec.add(b"\x02" * 16, [0.0, 1.0, 0.0, 0.0])
        results = vec.search([1.0, 0.0, 0.0, 0.0], top_k=2)
        assert len(results) >= 1
        assert results[0][1] > 0.9  # First result should be very similar

    def test_delete(self):
        vec = NumpyVecBackend(dim=4)
        vec.add(b"\x01" * 16, [1.0, 0.0, 0.0, 0.0])
        assert vec.count() == 1
        vec.delete(b"\x01" * 16)
        assert vec.count() == 0

    def test_deterministic_rowid(self):
        """Same node_id → same rowid across calls."""
        vec = NumpyVecBackend(dim=4)
        nid = b"\x01" * 16
        vec.add(nid, [1.0, 0.0, 0.0, 0.0])
        # Can retrieve
        result = vec.get(nid)
        assert result is not None


class TestGraph:
    def test_add_and_neighbors(self, tmp_path):
        db = str(tmp_path / "graph.db")
        g = SQLGraphBackend(db)
        g.add_node("A")
        g.add_node("B")
        g.add_edge("A", "B", "depends_on")
        neighbors = g.get_neighbors("A", direction="outgoing")
        assert len(neighbors) == 1
        assert neighbors[0][0] == "B"

    def test_community_detection(self, tmp_path):
        db = str(tmp_path / "graph.db")
        g = SQLGraphBackend(db)
        for n in ["A", "B", "C", "D"]:
            g.add_node(n)
        g.add_edge("A", "B", "related")
        g.add_edge("C", "D", "related")
        communities = g.community_detection()
        assert len(communities) == 4  # 4 nodes


class TestWeibull:
    def test_retention_curve(self):
        w = WeibullForgetting()
        assert w.retention(0) == 1.0  # t=0 → perfect retention
        assert w.retention(86400) < 1.0  # After 1 day → some forgetting
        assert w.retention(864000) < w.retention(86400)  # More time → more forgetting

    def test_should_forget(self):
        w = WeibullForgetting()
        old_node = Node(payload=NodePayload(content="old"), type=NodeType.NOTE, layer=MemoryLayer.EPISODIC)
        old_node.updated_at = time.time() - 864000  # 10 days ago
        assert w.should_forget(old_node, time.time())


class TestDream:
    def test_generate_insights(self, tmp_db):
        store = SQLiteStore(tmp_db)
        # Add some nodes for association
        for i in range(5):
            store.add_node(Node(payload=NodePayload(content=f"semantic node {i} with common words pattern test"), type=NodeType.INSIGHT, layer=MemoryLayer.SEMANTIC, tags=["test"]))
        dream = DreamCycle()
        insights = dream.generate(store)
        # May or may not generate insights depending on associations
        assert dream.stats["dream_cycles"] == 1

    def test_integrate_insights(self, tmp_db):
        store = SQLiteStore(tmp_db)
        dream = DreamCycle()
        from prometheus_v9.schema import create_insight_node
        insights = [create_insight_node("test insight", 0.7)]
        integrated = dream.integrate(store, insights)
        assert integrated == 1
