from __future__ import annotations

from pathlib import Path
import json
import sqlite3

import networkx as nx

from myelin.graph.models import KGEdge, KGNode


class GraphStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.graph = nx.MultiDiGraph()
        self._init_schema()
        self._load()

    def add_node(self, node: KGNode) -> None:
        self.graph.add_node(
            node.node_id,
            type=node.type.value,
            name=node.name,
            properties=dict(node.properties),
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO kg_nodes(node_id, type, name, properties)
                VALUES (?, ?, ?, ?)
                """,
                (node.node_id, node.type.value, node.name, json.dumps(node.properties)),
            )

    def add_edge(self, edge: KGEdge) -> None:
        self.graph.add_edge(
            edge.source_id,
            edge.target_id,
            key=edge.type.value,
            type=edge.type.value,
            properties=dict(edge.properties),
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO kg_edges(source_id, target_id, type, properties)
                VALUES (?, ?, ?, ?)
                """,
                (edge.source_id, edge.target_id, edge.type.value, json.dumps(edge.properties)),
            )

    def bfs_traverse(self, start_id: str, hops: int = 2) -> list[str]:
        if start_id not in self.graph:
            return []
        visited = {start_id}
        frontier = {start_id}
        ordered = [start_id]
        for _ in range(hops):
            next_frontier: set[str] = set()
            for node_id in frontier:
                neighbors = set(self.graph.successors(node_id)) | set(self.graph.predecessors(node_id))
                for neighbor in sorted(neighbors):
                    if neighbor in visited:
                        continue
                    visited.add(neighbor)
                    next_frontier.add(neighbor)
                    ordered.append(neighbor)
            frontier = next_frontier
            if not frontier:
                break
        return ordered

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS kg_nodes (
                    node_id TEXT PRIMARY KEY,
                    type TEXT NOT NULL,
                    name TEXT NOT NULL,
                    properties TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS kg_edges (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    type TEXT NOT NULL,
                    properties TEXT NOT NULL
                )
                """
            )

    def _load(self) -> None:
        with self._connect() as conn:
            for row in conn.execute("SELECT node_id, type, name, properties FROM kg_nodes"):
                self.graph.add_node(
                    row["node_id"],
                    type=row["type"],
                    name=row["name"],
                    properties=json.loads(row["properties"]),
                )
            for row in conn.execute("SELECT source_id, target_id, type, properties FROM kg_edges"):
                self.graph.add_edge(
                    row["source_id"],
                    row["target_id"],
                    key=row["type"],
                    type=row["type"],
                    properties=json.loads(row["properties"]),
                )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
