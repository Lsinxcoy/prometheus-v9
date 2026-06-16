"""Prometheus V9 — CLI (Typer + Rich).

11 commands covering all operations.
"""

from __future__ import annotations

import json
import sys
from typing import Any

import typer
from rich.console import Console
from rich.table import Table

app = typer.Typer(name="prometheus", help="Prometheus V9 — Self-Evolving AI Agent Memory Platform")
console = Console()


def _get_components() -> dict[str, Any]:
    """Lazy-load all components."""
    if not hasattr(_get_components, "_cache"):
        from prometheus_v9.config import get_config
        cfg = get_config()
        from prometheus_v9.store import SQLiteStore
        from prometheus_v9.vector import VectorEngine
        from prometheus_v9.graph import KnowledgeGraph
        from prometheus_v9.search import HybridSearch
        from prometheus_v9.weibull import WeibullEngine
        from prometheus_v9.engine import EvolutionEngine
        from prometheus_v9.fitness import FitnessEvaluator
        from prometheus_v9.coral import CoralHeartbeat
        from prometheus_v9.circuit_breaker import CircuitBreaker
        from prometheus_v9.confidence_gate import ConfidenceGate
        from prometheus_v9.rules import ForbiddenOps, PlanValidator, SafeHarbor
        from prometheus_v9.autonomy import AutonomyController
        from prometheus_v9.trust import TrustManager
        from prometheus_v9.initiative import InitiativeController

        store = SQLiteStore(db_path=cfg.store.db_path)
        vector = VectorEngine(model_name=cfg.vector.model_name)
        graph = KnowledgeGraph()
        search = HybridSearch(store, vector, graph)
        _get_components._cache = {  # type: ignore
            "store": store, "vector": vector, "graph": graph, "search": search,
            "weibull": WeibullEngine(), "engine": EvolutionEngine(),
            "fitness": FitnessEvaluator(), "coral": CoralHeartbeat(),
            "breaker": CircuitBreaker(), "gate": ConfidenceGate(),
            "forbidden": ForbiddenOps(), "validator": PlanValidator(),
            "harbor": SafeHarbor(), "autonomy": AutonomyController(level=cfg.governance.autonomy_level),
            "trust": TrustManager(), "initiative": InitiativeController(),
            "config": cfg,
        }
    return _get_components._cache  # type: ignore


@app.command()
def init(db_path: str = typer.Option("data/prometheus_v9.db", help="Database path")):
    """Initialize Prometheus V9 database."""
    from prometheus_v9.store import SQLiteStore
    store = SQLiteStore(db_path=db_path)
    count = store.count_nodes()
    console.print(f"[green]Database initialized at {db_path}[/green]")
    console.print(f"Current nodes: {count}")


@app.command()
def add(content: str = typer.Argument(..., help="Node content"),
        type: str = typer.Option("fact", help="Node type"),
        importance: float = typer.Option(0.5, help="Importance (0-1)")):
    """Add a memory node."""
    c = _get_components()
    from prometheus_v9.schema import NodeType, MemoryLayer, create_fact_node
    try:
        ntype = NodeType(type)
    except ValueError:
        ntype = NodeType.FACT
    node = create_fact_node(content=content, importance=importance)
    node.type = ntype
    vec = c["vector"].embed(content)
    node.set_embedding(vec)
    c["store"].add_node(node)
    c["graph"].add_node(node)
    console.print(f"[green]Created node:[/green] {node.hex_id[:12]}...")
    console.print(f"  Type: {node.type.value}, Layer: {node.layer.value}, Retention: {node.retention:.3f}")


@app.command()
def get(node_id: str = typer.Argument(..., help="Node hex ID")):
    """Get a memory node by ID."""
    c = _get_components()
    node = c["store"].get_node(bytes.fromhex(node_id))
    if not node:
        console.print(f"[red]Node not found:[/red] {node_id}")
        raise typer.Exit(1)
    console.print(f"[bold]Node {node.hex_id[:12]}[/bold]")
    console.print(f"  Type: {node.type.value}")
    console.print(f"  Content: {node.content[:200]}")
    console.print(f"  Layer: {node.layer.value}, Importance: {node.importance:.2f}")
    console.print(f"  Retention: {node.retention:.3f}, Trust: {node.trust_level.value}")
    console.print(f"  Access count: {node.access_count}, Age: {node.age_days:.1f} days")


@app.command()
def search(query: str = typer.Argument(..., help="Search query"),
           top_k: int = typer.Option(5, help="Number of results")):
    """Search memory nodes."""
    c = _get_components()
    results = c["search"].search(query, top_k=top_k)
    if not results:
        console.print("[yellow]No results found[/yellow]")
        return
    table = Table(title=f"Search: '{query}'")
    table.add_column("ID", style="cyan", width=12)
    table.add_column("Content", width=50)
    table.add_column("Score", style="green", width=8)
    table.add_column("Layer", width=10)
    table.add_column("Retention", style="yellow", width=10)
    for node, score in results:
        table.add_row(node.hex_id[:12], node.content[:50], f"{score:.4f}",
                      node.layer.value, f"{node.retention:.3f}")
    console.print(table)


@app.command()
def stats():
    """Show system statistics."""
    c = _get_components()
    table = Table(title="Prometheus V9 Statistics")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green")
    table.add_row("Total Nodes", str(c["store"].count_nodes()))
    table.add_row("Graph", json.dumps(c["graph"].stats()))
    table.add_row("Autonomy Level", f"L{c['autonomy'].level}")
    table.add_row("Gate Stats", json.dumps(c["gate"].stats()))
    console.print(table)


@app.command()
def evolve(seed: str = typer.Option("", help="Seed code"),
           generations: int = typer.Option(10, help="Generations to run")):
    """Run evolution engine."""
    c = _get_components()
    c["engine"].initialize(seed_code=seed)
    console.print(f"[green]Population initialized ({c['engine'].population_size} genomes)[/green]")
    for _ in range(generations):
        genomes = c["engine"].population
        results = c["fitness"].evaluate_batch(genomes)
        c["engine"].evolve_one_generation({gid: r for gid, r in results.items()})
        if c["engine"].is_converged:
            console.print("[yellow]Converged![/yellow]")
            break
    best = c["engine"].get_best()
    console.print(f"[green]Generation {c['engine'].generation}[/green]")
    console.print(f"  Best fitness: {c['engine'].best_fitness:.4f}")
    if best:
        console.print(f"  Best genome: {best.id}")


@app.command()
def coral():
    """Execute CORAL heartbeat cycle."""
    c = _get_components()
    from prometheus_v9.schema import MemoryLayer
    nodes = []
    for layer in MemoryLayer:
        nodes.extend(c["store"].get_nodes_by_layer(layer, limit=500))
    report = c["coral"].beat(nodes, c["engine"].get_history())
    console.print(f"[green]CORAL Beat #{report['beat']}[/green]")
    for phase in ["reflect", "consolidate", "redirect"]:
        if report[phase]:
            console.print(f"  {phase.title()}: {json.dumps(report[phase], indent=2)[:200]}")


@app.command()
def check(code: str = typer.Argument(..., help="Code to check")):
    """Check code for forbidden operations."""
    c = _get_components()
    is_safe, reason = c["forbidden"].check(code)
    if is_safe:
        console.print("[green]✓ Safe[/green]")
    else:
        console.print(f"[red]✗ Forbidden: {reason}[/red]")


@app.command()
def autonomy(level: int = typer.Argument(..., help="Autonomy level 0-4")):
    """Set autonomy level."""
    c = _get_components()
    c["autonomy"].level = level
    console.print(f"[green]Autonomy set to L{c['autonomy'].level}[/green]")


@app.command()
def sleep():
    """Execute Cognitive Sleep Cycle."""
    c = _get_components()
    from prometheus_v9.schema import MemoryLayer
    nodes = []
    for layer in MemoryLayer:
        nodes.extend(c["store"].get_nodes_by_layer(layer, limit=500))
    report = c["weibull"].execute_sleep_cycle(nodes)
    console.print(f"[green]Sleep Cycle #{report['cycle']}[/green]")
    console.print(f"  Integrated: {report['integrated']}")
    console.print(f"  Decayed: {report['decayed']}")
    console.print(f"  Promoted: {report['promoted']}")


@app.command()
def serve(host: str = typer.Option("0.0.0.0"), port: int = typer.Option(8082)):
    """Start HTTP API server."""
    import uvicorn
    from prometheus_v9.http import create_app
    app = create_app()
    console.print(f"[green]Starting Prometheus V9 on {host}:{port}[/green]")
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    app()
