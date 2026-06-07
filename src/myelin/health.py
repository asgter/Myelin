from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sqlite3

from myelin.config import Config


@dataclass(frozen=True)
class HealthReport:
    db_dir: Path
    storage_bytes: int
    llm_provider: str
    embedding_provider: str
    graph_nodes: int
    graph_edges: int
    degradation: str


class HealthMonitor:
    def __init__(self, config: Config) -> None:
        self.config = config

    def report(self) -> HealthReport:
        graph_path = self.config.db_dir / "graph.db"
        graph_nodes, graph_edges = _graph_counts(graph_path)
        return HealthReport(
            db_dir=self.config.db_dir,
            storage_bytes=_dir_size(self.config.db_dir),
            llm_provider=self.config.llm_provider,
            embedding_provider=self.config.embedding_provider,
            graph_nodes=graph_nodes,
            graph_edges=graph_edges,
            degradation="LLM-dependent features fall back to rule-based behavior when provider is unavailable.",
        )


def _dir_size(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def _graph_counts(path: Path) -> tuple[int, int]:
    if not path.exists():
        return 0, 0
    with sqlite3.connect(path) as conn:
        nodes = int(conn.execute("SELECT COUNT(*) FROM kg_nodes").fetchone()[0])
        edges = int(conn.execute("SELECT COUNT(*) FROM kg_edges").fetchone()[0])
    return nodes, edges
