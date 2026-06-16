"""Prometheus V9 — MCP Server (FastMCP).

8 tools for AI agent integration via Model Context Protocol.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

try:
    from mcp.server.fastmcp import FastMCP
    mcp = FastMCP("prometheus-v9")
except ImportError:
    # Fallback: create a stub for when mcp is not installed
    class _StubMCP:
        def tool(self, **kwargs):
            def decorator(fn):
                fn._mcp_tool = True
                return fn
            return decorator
    mcp = _StubMCP()  # type: ignore


def _get_store():
    from prometheus_v9.store import SQLiteStore
    from prometheus_v9.config import get_config
    cfg = get_config()
    return SQLiteStore(db_path=cfg.store.db_path)


def _get_vector():
    from prometheus_v9.vector import VectorEngine
    from prometheus_v9.config import get_config
    cfg = get_config()
    return VectorEngine(model_name=cfg.vector.model_name, dimension=cfg.vector.dimension)


@mcp.tool()
def add_memory(content: str, node_type: str = "fact", importance: float = 0.5,
               tags: str = "") -> str:
    """Add a memory node to Prometheus."""
    from prometheus_v9.schema import NodeType, create_fact_node
    store = _get_store()
    vector = _get_vector()
    try:
        ntype = NodeType(node_type)
    except ValueError:
        ntype = NodeType.FACT
    node = create_fact_node(content=content, importance=importance)
    node.type = ntype
    if tags:
        node.tags = [t.strip() for t in tags.split(",")]
    vec = vector.embed(content)
    node.set_embedding(vec)
    store.add_node(node)
    return f"Created: {node.hex_id[:12]} (type={node.type.value}, retention={node.retention:.3f})"


@mcp.tool()
def search_memory(query: str, top_k: int = 5) -> str:
    """Search memory nodes by query."""
    from prometheus_v9.graph import KnowledgeGraph
    from prometheus_v9.search import HybridSearch
    store = _get_store()
    vector = _get_vector()
    graph = KnowledgeGraph()
    search = HybridSearch(store, vector, graph)
    results = search.search(query, top_k=top_k)
    if not results:
        return "No results found"
    lines = []
    for node, score in results:
        lines.append(f"[{score:.3f}] {node.hex_id[:8]} ({node.layer.value}): {node.content[:80]}")
    return "\n".join(lines)


@mcp.tool()
def get_memory(node_id: str) -> str:
    """Get a specific memory node by hex ID."""
    store = _get_store()
    node = store.get_node(bytes.fromhex(node_id))
    if not node:
        return f"Node not found: {node_id}"
    return (f"ID: {node.hex_id}\nType: {node.type.value}\nLayer: {node.layer.value}\n"
            f"Content: {node.content}\nImportance: {node.importance:.2f}\n"
            f"Retention: {node.retention:.3f}\nTrust: {node.trust_level.value}\n"
            f"Access: {node.access_count}")


@mcp.tool()
def delete_memory(node_id: str) -> str:
    """Delete a memory node by hex ID."""
    store = _get_store()
    store.delete_node(bytes.fromhex(node_id))
    return f"Deleted: {node_id}"


@mcp.tool()
def check_safety(code: str) -> str:
    """Check code for forbidden operations."""
    from prometheus_v9.rules import ForbiddenOps
    forbidden = ForbiddenOps()
    is_safe, reason = forbidden.check(code)
    return "Safe" if is_safe else f"Forbidden: {reason}"


@mcp.tool()
def get_stats() -> str:
    """Get Prometheus system statistics."""
    store = _get_store()
    from prometheus_v9.schema import MemoryLayer
    counts = {layer.value: store.count_nodes(layer) for layer in MemoryLayer}
    total = store.count_nodes()
    return f"Total: {total}\n" + "\n".join(f"  {k}: {v}" for k, v in counts.items())


@mcp.tool()
def evolve_step(generations: int = 5) -> str:
    """Run evolution engine for N generations."""
    from prometheus_v9.engine import EvolutionEngine
    from prometheus_v9.fitness import FitnessEvaluator
    engine = EvolutionEngine()
    fitness = FitnessEvaluator()
    engine.initialize()
    for _ in range(generations):
        genomes = engine.population
        results = fitness.evaluate_batch(genomes)
        engine.evolve_one_generation({gid: r for gid, r in results.items()})
        if engine.is_converged:
            break
    return f"Generation {engine.generation}, Best fitness: {engine.best_fitness:.4f}"


@mcp.tool()
def sleep_cycle() -> str:
    """Execute Cognitive Sleep Cycle for memory maintenance."""
    from prometheus_v9.weibull import WeibullEngine
    from prometheus_v9.schema import MemoryLayer
    store = _get_store()
    weibull = WeibullEngine()
    nodes = []
    for layer in MemoryLayer:
        nodes.extend(store.get_nodes_by_layer(layer, limit=500))
    report = weibull.execute_sleep_cycle(nodes)
    return (f"Sleep Cycle #{report['cycle']}: "
            f"integrated={report['integrated']}, decayed={report['decayed']}, "
            f"promoted={report['promoted']}")


def run_mcp() -> None:
    """Run the MCP server."""
    if isinstance(mcp, FastMCP):
        mcp.run()
    else:
        logger.error("FastMCP not installed. Run: pip install mcp")
