"""Prometheus V9 — SQLite Store with WAL, FTS5, ACID, versioning, temporal queries."""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from contextlib import contextmanager
from typing import Any, Iterator

from prometheus_v9.schema import (
    Edge, EdgeType, MemoryLayer, Node, NodeType, Provenance, ProvenanceType,
    TrustLevel, Veracity, WeibullParams,
)

logger = logging.getLogger(__name__)


class SQLiteStore:
    """Thread-safe SQLite store with WAL, FTS5, version control, and temporal queries."""

    def __init__(self, db_path: str = "data/prometheus_v9.db", cache_size_mb: int = 64,
                 wal_mode: bool = True, fts_tokenizer: str = "unicode61") -> None:
        self._db_path = db_path
        self._cache_size = cache_size_mb
        self._wal_mode = wal_mode
        self._fts_tokenizer = fts_tokenizer
        self._local = threading.local()
        self._lock = threading.RLock()
        self._init_db()

    # ── Connection Management ──────────────────────────────────────────────

    def _get_conn(self) -> sqlite3.Connection:
        if not hasattr(self._local, "conn") or self._local.conn is None:
            self._local.conn = sqlite3.connect(self._db_path, check_same_thread=False)
            self._local.conn.row_factory = sqlite3.Row
            self._configure(self._local.conn)
        return self._local.conn

    def _configure(self, conn: sqlite3.Connection) -> None:
        conn.execute(f"PRAGMA cache_size=-{self._cache_size * 1024}")
        conn.execute("PRAGMA mmap_size=536870912")  # 512MB
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA synchronous=NORMAL")
        if self._wal_mode:
            conn.execute("PRAGMA journal_mode=WAL")

    # ── Schema ─────────────────────────────────────────────────────────────

    def _init_db(self) -> None:
        conn = self._get_conn()
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS nodes (
                id BLOB PRIMARY KEY,
                type TEXT NOT NULL DEFAULT 'fact',
                content TEXT NOT NULL DEFAULT '',
                layer TEXT NOT NULL DEFAULT 'working',
                importance REAL NOT NULL DEFAULT 0.5,
                confidence REAL NOT NULL DEFAULT 0.5,
                trust_level TEXT NOT NULL DEFAULT 'pending',
                veracity TEXT NOT NULL DEFAULT 'unverified',
                weibull_lam REAL NOT NULL DEFAULT 7.0,
                weibull_k REAL NOT NULL DEFAULT 0.8,
                provenance_source TEXT NOT NULL DEFAULT 'user_input',
                provenance_agent_id TEXT NOT NULL DEFAULT '',
                provenance_session_id TEXT NOT NULL DEFAULT '',
                provenance_confidence REAL NOT NULL DEFAULT 0.5,
                tags TEXT NOT NULL DEFAULT '[]',
                valid_from REAL NOT NULL DEFAULT 0.0,
                valid_to REAL NOT NULL DEFAULT 9e18,
                embedding BLOB,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                access_count INTEGER NOT NULL DEFAULT 0,
                consecutive_hits INTEGER NOT NULL DEFAULT 0,
                metadata TEXT NOT NULL DEFAULT '{}'
            );

            CREATE TABLE IF NOT EXISTS edges (
                id BLOB PRIMARY KEY,
                source_id BLOB NOT NULL,
                target_id BLOB NOT NULL,
                type TEXT NOT NULL DEFAULT 'semantic',
                weight REAL NOT NULL DEFAULT 1.0,
                created_at REAL NOT NULL,
                metadata TEXT NOT NULL DEFAULT '{}',
                FOREIGN KEY (source_id) REFERENCES nodes(id) ON DELETE CASCADE,
                FOREIGN KEY (target_id) REFERENCES nodes(id) ON DELETE CASCADE,
                UNIQUE(source_id, target_id, type)
            );

            CREATE TABLE IF NOT EXISTS node_versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                node_id BLOB NOT NULL,
                content TEXT,
                importance REAL,
                confidence REAL,
                timestamp REAL NOT NULL
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS nodes_fts USING fts5(
                content, tags,
                tokenize='unicode61',
                content='nodes',
                content_rowid='rowid'
            );

            CREATE INDEX IF NOT EXISTS idx_nodes_type ON nodes(type);
            CREATE INDEX IF NOT EXISTS idx_nodes_layer ON nodes(layer);
            CREATE INDEX IF NOT EXISTS idx_nodes_importance ON nodes(importance);
            CREATE INDEX IF NOT EXISTS idx_nodes_created_at ON nodes(created_at);
            CREATE INDEX IF NOT EXISTS idx_nodes_valid ON nodes(valid_from, valid_to);
            CREATE INDEX IF NOT EXISTS idx_edges_source ON edges(source_id);
            CREATE INDEX IF NOT EXISTS idx_edges_target ON edges(target_id);
            CREATE INDEX IF NOT EXISTS idx_edges_type ON edges(type);
        """)
        # Triggers to keep FTS in sync — using rowid directly, no JOIN mismatch
        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS nodes_ai AFTER INSERT ON nodes BEGIN
                INSERT INTO nodes_fts(rowid, content, tags)
                VALUES (NEW.rowid, NEW.content, NEW.tags);
            END;
        """)
        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS nodes_ad AFTER DELETE ON nodes BEGIN
                INSERT INTO nodes_fts(nodes_fts, rowid, content, tags)
                VALUES('delete', OLD.rowid, OLD.content, OLD.tags);
            END;
        """)
        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS nodes_au AFTER UPDATE ON nodes BEGIN
                INSERT INTO nodes_fts(nodes_fts, rowid, content, tags)
                VALUES('delete', OLD.rowid, OLD.content, OLD.tags);
                INSERT INTO nodes_fts(rowid, content, tags)
                VALUES (NEW.rowid, NEW.content, NEW.tags);
            END;
        """)
        conn.commit()

    # ── Transactions ───────────────────────────────────────────────────────

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        conn = self._get_conn()
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    # ── Node CRUD ──────────────────────────────────────────────────────────

    def add_node(self, node: Node) -> None:
        with self._lock:
            conn = self._get_conn()
            conn.execute("""
                INSERT OR REPLACE INTO nodes
                (id, type, content, layer, importance, confidence, trust_level, veracity,
                 weibull_lam, weibull_k, provenance_source, provenance_agent_id,
                 provenance_session_id, provenance_confidence, tags, valid_from, valid_to,
                 embedding, created_at, updated_at, access_count, consecutive_hits, metadata)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                node.id, node.type.value, node.content, node.layer.value,
                node.importance, node.confidence, node.trust_level.value, node.veracity.value,
                node.weibull.lam, node.weibull.k, node.provenance.source.value,
                node.provenance.agent_id, node.provenance.session_id, node.provenance.confidence,
                json.dumps(node.tags), node.valid_from, node.valid_to,
                node.embedding, node.created_at, node.updated_at,
                node.access_count, node.consecutive_hits, json.dumps(node.metadata),
            ))
            conn.commit()

    def get_node(self, node_id: bytes) -> Node | None:
        conn = self._get_conn()
        row = conn.execute("SELECT * FROM nodes WHERE id = ?", (node_id,)).fetchone()
        if row is None:
            return None
        node = self._row_to_node(row)
        node.touch()
        self._update_access(node)
        return node

    def update_node(self, node: Node) -> None:
        with self._lock:
            conn = self._get_conn()
            # Save version before update
            conn.execute("""
                INSERT INTO node_versions (node_id, content, importance, confidence, timestamp)
                VALUES (?, ?, ?, ?, ?)
            """, (node.id, node.content, node.importance, node.confidence, time.time()))
            conn.execute("""
                UPDATE nodes SET
                    type=?, content=?, layer=?, importance=?, confidence=?,
                    trust_level=?, veracity=?, weibull_lam=?, weibull_k=?,
                    provenance_source=?, provenance_agent_id=?, provenance_session_id=?,
                    provenance_confidence=?, tags=?, valid_from=?, valid_to=?,
                    embedding=?, updated_at=?, access_count=?, consecutive_hits=?, metadata=?
                WHERE id=?
            """, (
                node.type.value, node.content, node.layer.value, node.importance, node.confidence,
                node.trust_level.value, node.veracity.value, node.weibull.lam, node.weibull.k,
                node.provenance.source.value, node.provenance.agent_id, node.provenance.session_id,
                node.provenance.confidence, json.dumps(node.tags), node.valid_from, node.valid_to,
                node.embedding, node.updated_at, node.access_count, node.consecutive_hits,
                json.dumps(node.metadata), node.id,
            ))
            conn.commit()

    def delete_node(self, node_id: bytes) -> None:
        with self._lock:
            conn = self._get_conn()
            conn.execute("DELETE FROM nodes WHERE id = ?", (node_id,))
            conn.commit()

    def search_fts(self, query: str, limit: int = 20) -> list[Node]:
        conn = self._get_conn()
        rows = conn.execute("""
            SELECT n.* FROM nodes n
            JOIN nodes_fts fts ON n.rowid = fts.rowid
            WHERE nodes_fts MATCH ?
            ORDER BY n.importance DESC
            LIMIT ?
        """, (query, limit)).fetchall()
        return [self._row_to_node(r) for r in rows]

    def get_nodes_by_type(self, type_: NodeType, limit: int = 100) -> list[Node]:
        conn = self._get_conn()
        rows = conn.execute(
            "SELECT * FROM nodes WHERE type = ? ORDER BY importance DESC LIMIT ?",
            (type_.value, limit),
        ).fetchall()
        return [self._row_to_node(r) for r in rows]

    def get_nodes_by_layer(self, layer: MemoryLayer, limit: int = 100) -> list[Node]:
        conn = self._get_conn()
        rows = conn.execute(
            "SELECT * FROM nodes WHERE layer = ? ORDER BY importance DESC LIMIT ?",
            (layer.value, limit),
        ).fetchall()
        return [self._row_to_node(r) for r in rows]

    def get_nodes_by_time_range(self, t_from: float, t_to: float,
                                 limit: int = 100, layer: MemoryLayer | None = None) -> list[Node]:
        q = "SELECT * FROM nodes WHERE valid_from <= ? AND valid_to >= ?"
        params: list[Any] = [t_to, t_from]
        if layer:
            q += " AND layer = ?"
            params.append(layer.value)
        q += " ORDER BY importance DESC LIMIT ?"
        params.append(limit)
        conn = self._get_conn()
        rows = conn.execute(q, params).fetchall()
        return [self._row_to_node(r) for r in rows]

    def count_nodes(self, layer: MemoryLayer | None = None) -> int:
        conn = self._get_conn()
        if layer:
            row = conn.execute("SELECT COUNT(*) FROM nodes WHERE layer = ?", (layer.value,)).fetchone()
        else:
            row = conn.execute("SELECT COUNT(*) FROM nodes").fetchone()
        return row[0] if row else 0

    # ── Edge CRUD ──────────────────────────────────────────────────────────

    def add_edge(self, edge: Edge) -> None:
        with self._lock:
            conn = self._get_conn()
            conn.execute("""
                INSERT OR REPLACE INTO edges (id, source_id, target_id, type, weight, created_at, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (edge.id, edge.source_id, edge.target_id, edge.type.value,
                  edge.weight, edge.created_at, json.dumps(edge.metadata)))
            conn.commit()

    def get_edges(self, node_id: bytes, direction: str = "both") -> list[Edge]:
        conn = self._get_conn()
        rows: list[sqlite3.Row] = []
        if direction in ("outgoing", "both"):
            rows += conn.execute("SELECT * FROM edges WHERE source_id = ?", (node_id,)).fetchall()
        if direction in ("incoming", "both"):
            rows += conn.execute("SELECT * FROM edges WHERE target_id = ?", (node_id,)).fetchall()
        return [self._row_to_edge(r) for r in rows]

    def get_neighbors(self, node_id: bytes, limit: int = 20) -> list[Node]:
        conn = self._get_conn()
        rows = conn.execute("""
            SELECT n.* FROM nodes n
            JOIN edges e ON (e.target_id = n.id OR e.source_id = n.id)
            WHERE (e.source_id = ? OR e.target_id = ?) AND n.id != ?
            ORDER BY n.importance DESC LIMIT ?
        """, (node_id, node_id, node_id, limit)).fetchall()
        return [self._row_to_node(r) for r in rows]

    def get_node_versions(self, node_id: bytes, limit: int = 10) -> list[dict]:
        conn = self._get_conn()
        rows = conn.execute(
            "SELECT * FROM node_versions WHERE node_id = ? ORDER BY timestamp DESC LIMIT ?",
            (node_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    # ── Helpers ────────────────────────────────────────────────────────────

    def _update_access(self, node: Node) -> None:
        conn = self._get_conn()
        conn.execute(
            "UPDATE nodes SET access_count=?, consecutive_hits=?, updated_at=? WHERE id=?",
            (node.access_count, node.consecutive_hits, node.updated_at, node.id),
        )
        conn.commit()

    def _row_to_node(self, row: sqlite3.Row) -> Node:
        prov = Provenance(
            source=ProvenanceType(row["provenance_source"]),
            agent_id=row["provenance_agent_id"],
            session_id=row["provenance_session_id"],
            confidence=row["provenance_confidence"],
        )
        return Node(
            id=row["id"], type=NodeType(row["type"]), content=row["content"],
            layer=MemoryLayer(row["layer"]), importance=row["importance"],
            confidence=row["confidence"], trust_level=TrustLevel(row["trust_level"]),
            veracity=Veracity(row["veracity"]),
            weibull=WeibullParams(lam=row["weibull_lam"], k=row["weibull_k"]),
            provenance=prov,
            tags=json.loads(row["tags"]) if row["tags"] else [],
            valid_from=row["valid_from"], valid_to=row["valid_to"],
            embedding=row["embedding"] or b"",
            created_at=row["created_at"], updated_at=row["updated_at"],
            access_count=row["access_count"], consecutive_hits=row["consecutive_hits"],
            metadata=json.loads(row["metadata"]) if row["metadata"] else {},
        )

    def _row_to_edge(self, row: sqlite3.Row) -> Edge:
        return Edge(
            id=row["id"], source_id=row["source_id"], target_id=row["target_id"],
            type=EdgeType(row["type"]), weight=row["weight"],
            created_at=row["created_at"],
            metadata=json.loads(row["metadata"]) if row["metadata"] else {},
        )
