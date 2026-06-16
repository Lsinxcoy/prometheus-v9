"""Prometheus V9 — HTTP API (FastAPI).

20 endpoints covering all operations: memory, evolution, safety, governance.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


# ── Request/Response Models ────────────────────────────────────────────────

class NodeCreate(BaseModel):
    content: str
    type: str = "fact"
    layer: str = "working"
    importance: float = 0.5
    tags: list[str] = Field(default_factory=list)

class NodeResponse(BaseModel):
    id: str
    type: str
    content: str
    layer: str
    importance: float
    confidence: float
    trust_level: str
    retention: float
    age_days: float
    access_count: int

class SearchRequest(BaseModel):
    query: str
    top_k: int = 10
    layer: str | None = None
    min_importance: float = 0.0

class EvolutionRequest(BaseModel):
    seed_code: str = ""
    generations: int = 10

class FitnessRequest(BaseModel):
    genome_id: str
    execution_result: dict[str, Any] | None = None
    llm_feedback: str | None = None

class AutonomyRequest(BaseModel):
    level: int = Field(ge=0, le=4)

class InitiativeRequest(BaseModel):
    level: int = Field(ge=0, le=6)
    action_type: str
    description: str
    confidence: float = Field(ge=0.0, le=1.0)


# ── App Factory ────────────────────────────────────────────────────────────

def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="Prometheus V9",
        description="Self-Evolving AI Agent Memory Platform",
        version="9.0.0",
    )

    # Lazy-initialized components
    _components: dict[str, Any] = {}

    def _get_components() -> dict[str, Any]:
        if not _components:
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
            vector = VectorEngine(model_name=cfg.vector.model_name, dimension=cfg.vector.dimension)
            graph = KnowledgeGraph()
            search = HybridSearch(store, vector, graph, rrf_k=cfg.search.rrf_k, mmr_lambda=cfg.search.mmr_lambda)
            weibull = WeibullEngine()
            engine = EvolutionEngine(population_size=cfg.evolution.population_size)
            fitness = FitnessEvaluator()
            coral = CoralHeartbeat()
            breaker = CircuitBreaker(failure_threshold=cfg.safety.circuit_breaker_threshold)
            gate = ConfidenceGate()
            forbidden = ForbiddenOps()
            validator = PlanValidator(forbidden)
            harbor = SafeHarbor(confidence_threshold=cfg.safety.safe_harbor_threshold)
            autonomy = AutonomyController(level=cfg.governance.autonomy_level)
            trust = TrustManager()
            initiative = InitiativeController(
                enabled=cfg.governance.initiative_enabled,
                max_per_day=cfg.governance.initiative_max_per_day,
                confidence_gate=gate, forbidden_ops=forbidden,
            )
            _components.update({
                "store": store, "vector": vector, "graph": graph, "search": search,
                "weibull": weibull, "engine": engine, "fitness": fitness, "coral": coral,
                "breaker": breaker, "gate": gate, "forbidden": forbidden, "validator": validator,
                "harbor": harbor, "autonomy": autonomy, "trust": trust, "initiative": initiative,
                "config": cfg,
            })
        return _components

    # ── Health ─────────────────────────────────────────────────────────────

    @app.get("/health")
    async def health():
        return {"status": "ok", "version": "9.0.0", "timestamp": time.time()}

    # ── Memory Endpoints ───────────────────────────────────────────────────

    @app.post("/nodes", response_model=NodeResponse)
    async def create_node(req: NodeCreate):
        c = _get_components()
        from prometheus_v9.schema import NodeType, MemoryLayer, create_fact_node
        try:
            ntype = NodeType(req.type)
        except ValueError:
            ntype = NodeType.FACT
        try:
            layer = MemoryLayer(req.layer)
        except ValueError:
            layer = MemoryLayer.WORKING
        node = create_fact_node(content=req.content, importance=req.importance)
        node.type = ntype
        node.layer = layer
        node.tags = req.tags
        # Embed content
        vec = c["vector"].embed(req.content)
        node.set_embedding(vec)
        c["store"].add_node(node)
        c["graph"].add_node(node)
        return NodeResponse(
            id=node.hex_id, type=node.type.value, content=node.content,
            layer=node.layer.value, importance=node.importance,
            confidence=node.confidence, trust_level=node.trust_level.value,
            retention=node.retention, age_days=node.age_days,
            access_count=node.access_count,
        )

    @app.get("/nodes/{node_id}")
    async def get_node(node_id: str):
        c = _get_components()
        node = c["store"].get_node(bytes.fromhex(node_id))
        if not node:
            raise HTTPException(404, "Node not found")
        return NodeResponse(
            id=node.hex_id, type=node.type.value, content=node.content,
            layer=node.layer.value, importance=node.importance,
            confidence=node.confidence, trust_level=node.trust_level.value,
            retention=node.retention, age_days=node.age_days,
            access_count=node.access_count,
        )

    @app.delete("/nodes/{node_id}")
    async def delete_node(node_id: str):
        c = _get_components()
        c["store"].delete_node(bytes.fromhex(node_id))
        c["graph"].remove_node(node_id)
        return {"deleted": node_id}

    @app.post("/search")
    async def search_nodes(req: SearchRequest):
        c = _get_components()
        from prometheus_v9.schema import MemoryLayer
        layer = None
        if req.layer:
            try:
                layer = MemoryLayer(req.layer)
            except ValueError:
                pass
        results = c["search"].search(req.query, top_k=req.top_k, layer=layer, min_importance=req.min_importance)
        return [{"id": n.hex_id, "content": n.content[:200], "score": round(s, 4),
                 "layer": n.layer.value, "retention": round(n.retention, 3)} for n, s in results]

    @app.get("/stats")
    async def get_stats():
        c = _get_components()
        return {
            "nodes": c["store"].count_nodes(),
            "graph": c["graph"].stats(),
            "breaker": c["breaker"].get_all_states(),
            "gate": c["gate"].stats(),
            "autonomy": c["autonomy"].level,
        }

    # ── Evolution Endpoints ────────────────────────────────────────────────

    @app.post("/evolution/init")
    async def init_evolution(req: EvolutionRequest):
        c = _get_components()
        pop = c["engine"].initialize(seed_code=req.seed_code)
        return {"population_size": len(pop), "generation": 0}

    @app.post("/evolution/step")
    async def step_evolution():
        c = _get_components()
        genomes = c["engine"].population
        results = c["fitness"].evaluate_batch(genomes)
        new_pop = c["engine"].evolve_one_generation(
            {gid: r for gid, r in results.items()}
        )
        return {
            "generation": c["engine"].generation,
            "best_fitness": round(c["engine"].best_fitness, 4),
            "converged": c["engine"].is_converged,
            "population_size": len(new_pop),
        }

    @app.get("/evolution/status")
    async def evolution_status():
        c = _get_components()
        best = c["engine"].get_best()
        return {
            "generation": c["engine"].generation,
            "best_fitness": round(c["engine"].best_fitness, 4),
            "converged": c["engine"].is_converged,
            "best_genome": best.id if best else None,
            "history_length": len(c["engine"].get_history()),
        }

    # ── Safety Endpoints ───────────────────────────────────────────────────

    @app.post("/safety/check")
    async def safety_check(code: str = Query(...)):
        c = _get_components()
        is_safe, reason = c["forbidden"].check(code)
        return {"safe": is_safe, "reason": reason if not is_safe else ""}

    @app.post("/safety/validate-plan")
    async def validate_plan(plan: list[dict[str, str]]):
        c = _get_components()
        return c["validator"].validate(plan)

    @app.get("/safety/breakers")
    async def get_breakers():
        c = _get_components()
        return c["breaker"].get_all_states()

    @app.post("/safety/breakers/{name}/reset")
    async def reset_breaker(name: str):
        c = _get_components()
        c["breaker"].reset(name)
        return {"reset": name}

    # ── Governance Endpoints ───────────────────────────────────────────────

    @app.post("/governance/autonomy")
    async def set_autonomy(req: AutonomyRequest):
        c = _get_components()
        c["autonomy"].level = req.level
        return {"level": c["autonomy"].level}

    @app.get("/governance/autonomy")
    async def get_autonomy():
        c = _get_components()
        return {"level": c["autonomy"].level}

    @app.post("/governance/initiative")
    async def execute_initiative(req: InitiativeRequest):
        c = _get_components()
        action = c["initiative"].execute_initiative(
            level=req.level, action_type=req.action_type,
            description=req.description, confidence=req.confidence,
        )
        return {"approved": action.approved, "result": action.result, "level": action.level}

    @app.get("/governance/trust/{node_id}")
    async def evaluate_trust(node_id: str):
        c = _get_components()
        node = c["store"].get_node(bytes.fromhex(node_id))
        if not node:
            raise HTTPException(404, "Node not found")
        neighbors = c["store"].get_neighbors(node.id, limit=10)
        new_trust = c["trust"].evaluate_trust(node, neighbors)
        return {"node_id": node_id, "trust_level": new_trust.value}

    # ── CORAL Heartbeat ────────────────────────────────────────────────────

    @app.post("/coral/beat")
    async def coral_beat():
        c = _get_components()
        nodes = []
        for layer in ["working", "episodic", "semantic"]:
            from prometheus_v9.schema import MemoryLayer
            nodes.extend(c["store"].get_nodes_by_layer(MemoryLayer(layer), limit=500))
        report = c["coral"].beat(nodes, c["engine"].get_history())
        return report

    return app
