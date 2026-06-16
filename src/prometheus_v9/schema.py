"""Prometheus V9 — Schema: Core data models.

Single source of truth for all data types. No re-exports, no duplicates.
"""

from __future__ import annotations

import hashlib
import math
import struct
import time
import threading
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


# ── Enums ──────────────────────────────────────────────────────────────────────

class NodeType(str, Enum):
    """Memory node categories — kept minimal, extensible via registry."""
    FACT = "fact"
    INSIGHT = "insight"
    EPISODE = "episode"
    SKILL = "skill"
    PATTERN = "pattern"
    BELIEF = "belief"
    FORESIGHT = "foresight"
    GOAL = "goal"
    AGENT = "agent"
    TOOL = "tool"
    HALLWAY = "hallway"
    EVOLUTION_RECORD = "evolution_record"
    DREAM_RECORD = "dream_record"
    CURIOSITY_ITEM = "curiosity_item"
    AUDIT_LOG = "audit_log"


class EdgeType(str, Enum):
    """Directed relationships between nodes."""
    TEMPORAL = "temporal"
    CAUSAL = "causal"
    SEMANTIC = "semantic"
    REFERENTIAL = "referential"
    CONFLICT = "conflict"
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    REFINES = "refines"
    EVOLVES_TO = "evolves_to"
    CONSOLIDATED_FROM = "consolidated_from"
    HALLWAY = "hallway"
    DEPENDS_ON = "depends_on"
    TRIGGERS = "triggers"


class MemoryLayer(str, Enum):
    """Five-layer memory hierarchy with distinct decay profiles."""
    WORKING = "working"
    EPISODIC = "episodic"
    SEMANTIC = "semantic"
    PROCEDURAL = "procedural"
    ARCHIVE = "archive"


class TrustLevel(str, Enum):
    """Three-level knowledge trust system (from knowledge-conversion research)."""
    PENDING = "pending"        # Single source, not yet verified
    HIGH_SIGNAL = "high_signal" # 2+ independent cross-validated sources
    VERIFIED = "verified"       # Actually used and proven effective


class Veracity(str, Enum):
    """Knowledge confidence levels."""
    UNVERIFIED = "unverified"
    HIGH = "high"
    CONFIRMED = "confirmed"
    INFERRED = "inferred"
    DISPUTED = "disputed"
    DEPRECATED = "deprecated"


class ProvenanceType(str, Enum):
    """Where knowledge originated."""
    USER_INPUT = "user_input"
    AGENT_OUTPUT = "agent_output"
    TOOL_RESULT = "tool_result"
    EVOLUTION = "evolution"
    CONSOLIDATION = "consolidation"
    DREAM = "dream"
    IMPORTED = "imported"


# ── Weibull Defaults per Layer ─────────────────────────────────────────────────

WEIBULL_DEFAULTS: dict[MemoryLayer, tuple[float, float]] = {
    # (lambda/scale_days, k/shape)
    MemoryLayer.WORKING:    (1.0,   0.5),   # k<1: rapid initial decay, slow tail
    MemoryLayer.EPISODIC:   (7.0,   0.8),   # k≈1: near-exponential
    MemoryLayer.SEMANTIC:   (30.0,  1.2),   # k>1: resistant then rapid
    MemoryLayer.PROCEDURAL: (365.0, 1.5),   # k>1: skills persist long
    MemoryLayer.ARCHIVE:    (1095.0, 2.0),  # k=2: near-permanent
}


# ── Helper Functions ───────────────────────────────────────────────────────────

def generate_uuidv7() -> bytes:
    """Generate time-ordered UUIDv7 as 16 bytes."""
    ns = time.time_ns() // 1_000_000  # ms since epoch
    uuid_bytes = struct.pack(">Q", ns << 16 | (uuid.getnode() & 0xFFFF))[:8]
    uuid_bytes += uuid.uuid4().bytes[8:]
    # Set version (0111) and variant (10)
    b = bytearray(uuid_bytes)
    b[6] = (b[6] & 0x0F) | 0x70  # version 7
    b[8] = (b[8] & 0x3F) | 0x80  # variant 10
    return bytes(b)


def compute_checksum(data: str | bytes) -> str:
    """First 16 hex chars of SHA-256."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()[:16]


# ── Data Classes ───────────────────────────────────────────────────────────────

@dataclass
class WeibullParams:
    """Weibull retention parameters for a memory layer."""
    lam: float = 7.0   # scale (lambda) in days
    k: float = 0.8     # shape (kappa)

    @classmethod
    def for_layer(cls, layer: MemoryLayer) -> WeibullParams:
        lam, k = WEIBULL_DEFAULTS.get(layer, (7.0, 0.8))
        return cls(lam=lam, k=k)


@dataclass
class Provenance:
    """Full lineage tracking for knowledge origin."""
    source: ProvenanceType = ProvenanceType.USER_INPUT
    agent_id: str = ""
    session_id: str = ""
    confidence: float = 0.5
    lineage: list[str] = field(default_factory=list)  # parent_id → grandparent → ...


@dataclass
class ActionHook:
    """Executable trigger: 'When X, do Y' — not a wish, but a rule."""
    trigger: str        # Condition: "When encountering X"
    action: str         # Action: "Execute Y"
    priority: int = 5   # 1=highest, 10=lowest
    last_triggered: float = 0.0
    trigger_count: int = 0

    def should_trigger(self, context: str) -> bool:
        """Check if trigger keywords appear in context."""
        keywords = [kw.strip().lower() for kw in self.trigger.split(",")]
        ctx_lower = context.lower()
        return any(kw in ctx_lower for kw in keywords if kw)

    def record_trigger(self) -> None:
        self.last_triggered = time.time()
        self.trigger_count += 1


@dataclass
class Node:
    """Core memory unit — a single knowledge node in the graph."""
    id: bytes = field(default_factory=generate_uuidv7)
    type: NodeType = NodeType.FACT
    content: str = ""
    layer: MemoryLayer = MemoryLayer.WORKING
    importance: float = 0.5
    confidence: float = 0.5
    trust_level: TrustLevel = TrustLevel.PENDING
    veracity: Veracity = Veracity.UNVERIFIED
    weibull: WeibullParams = field(default_factory=WeibullParams)
    provenance: Provenance = field(default_factory=Provenance)
    tags: list[str] = field(default_factory=list)
    action_hooks: list[ActionHook] = field(default_factory=list)
    valid_from: float = 0.0
    valid_to: float = float("inf")
    embedding: bytes = b""      # compressed float32 vector
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    access_count: int = 0
    consecutive_hits: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def hex_id(self) -> str:
        return self.id.hex()

    @property
    def age_days(self) -> float:
        return max(0.0, (time.time() - self.created_at) / 86400.0)

    @property
    def retention(self) -> float:
        """Compute Weibull retention score."""
        age = self.age_days
        if age <= 0:
            return min(1.0, self.importance)
        raw = math.exp(-((age / self.weibull.lam) ** self.weibull.k))
        recall_boost = 1.0 + min(self.consecutive_hits, 20) * 0.2
        return min(1.0, self.importance * raw * recall_boost)

    def touch(self) -> None:
        """Record access — increments stats and updates timestamp."""
        self.access_count += 1
        self.consecutive_hits += 1
        self.updated_at = time.time()

    def set_embedding(self, vec: list[float]) -> None:
        """Compress float32 vector into bytes for storage."""
        self.embedding = struct.pack(f"{len(vec)}f", *vec)

    def get_embedding(self, dim: int = 384) -> list[float]:
        """Decompress bytes back to float32 vector."""
        if not self.embedding:
            return []
        expected = dim * 4
        if len(self.embedding) < expected:
            return []
        return list(struct.unpack(f"{dim}f", self.embedding[:expected]))

    def is_valid_at(self, timestamp: float) -> bool:
        """Check temporal validity."""
        return self.valid_from <= timestamp <= self.valid_to


@dataclass
class Edge:
    """Directed relationship between two nodes."""
    id: bytes = field(default_factory=generate_uuidv7)
    source_id: bytes = b""
    target_id: bytes = b""
    type: EdgeType = EdgeType.SEMANTIC
    weight: float = 1.0
    created_at: float = field(default_factory=time.time)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def hex_id(self) -> str:
        return self.id.hex()


@dataclass
class FitnessResult:
    """Result of three-stage fitness evaluation."""
    composite: float = 0.0
    static_score: float = 0.0
    dynamic_score: float = 0.0
    llm_score: float = 0.0
    can_promote: bool = False
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class Genome:
    """Evolvable code unit for the evolution engine."""
    id: str = ""
    code: str = ""
    fitness: float = 0.0
    skills: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    config: dict[str, Any] = field(default_factory=dict)
    fingerprint: str = ""
    generation: int = 0
    parent_id: str = ""

    def __post_init__(self) -> None:
        if not self.fingerprint and self.code:
            self.fingerprint = compute_checksum(self.code)
        if not self.id:
            self.id = f"genome_{self.generation}_{self.fingerprint[:8]}"


# ── Dynamic Type Registry ─────────────────────────────────────────────────────

class _TypeRegistry:
    """Thread-safe registry for extending enums at runtime."""

    def __init__(self, static_enum: type[Enum]) -> None:
        self._static = static_enum
        self._dynamic: dict[str, str] = {}
        self._lock = threading.Lock()

    def register(self, name: str, description: str = "") -> None:
        with self._lock:
            if name in {e.value for e in self._static}:
                raise ValueError(f"'{name}' conflicts with static {self._static.__name__}")
            self._dynamic[name] = description

    def is_registered(self, name: str) -> bool:
        return name in {e.value for e in self._static} or name in self._dynamic

    def all_types(self) -> list[str]:
        static = [e.value for e in self._static]
        return static + list(self._dynamic.keys())

    def dynamic_types(self) -> dict[str, str]:
        return dict(self._dynamic)


NODE_TYPES = _TypeRegistry(NodeType)
EDGE_TYPES = _TypeRegistry(EdgeType)


# ── Node Factory Functions ─────────────────────────────────────────────────────

def create_fact_node(content: str, importance: float = 0.5, **kwargs: Any) -> Node:
    return Node(type=NodeType.FACT, content=content, importance=importance, **kwargs)

def create_insight_node(content: str, importance: float = 0.6, **kwargs: Any) -> Node:
    return Node(type=NodeType.INSIGHT, content=content, importance=importance, **kwargs)

def create_episode_node(content: str, importance: float = 0.4, **kwargs: Any) -> Node:
    return Node(type=NodeType.EPISODE, content=content, importance=importance, **kwargs)

def create_skill_node(content: str, importance: float = 0.7, **kwargs: Any) -> Node:
    return Node(type=NodeType.SKILL, content=content, importance=importance, **kwargs)

def create_pattern_node(content: str, importance: float = 0.6, **kwargs: Any) -> Node:
    return Node(type=NodeType.PATTERN, content=content, importance=importance, **kwargs)

def create_goal_node(content: str, importance: float = 0.8, **kwargs: Any) -> Node:
    return Node(type=NodeType.GOAL, content=content, importance=importance, **kwargs)

def create_evolution_record(content: str, **kwargs: Any) -> Node:
    return Node(type=NodeType.EVOLUTION_RECORD, content=content, importance=0.7, **kwargs)

def create_dream_record(content: str, **kwargs: Any) -> Node:
    return Node(type=NodeType.DREAM_RECORD, content=content, importance=0.5, **kwargs)

def create_audit_log(content: str, **kwargs: Any) -> Node:
    return Node(type=NodeType.AUDIT_LOG, content=content, importance=0.3, **kwargs)
