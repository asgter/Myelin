from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import sqlite3


@dataclass(frozen=True)
class FulltextResult:
    chunk_id: str
    text: str
    metadata: dict[str, str]
    score: float


class FTSStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def add(self, chunk_id: str, text: str, metadata: dict[str, str] | None = None) -> None:
        metadata = metadata or {}
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO chunks(chunk_id, text, source_path, chunk_index) VALUES (?, ?, ?, ?)",
                (chunk_id, text, metadata.get("source_path", ""), metadata.get("chunk_index", "")),
            )
            conn.execute(
                "INSERT OR REPLACE INTO chunks_fts(rowid, chunk_id, text) "
                "VALUES ((SELECT rowid FROM chunks WHERE chunk_id = ?), ?, ?)",
                (chunk_id, chunk_id, text),
            )

    def exists(self, chunk_id: str) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT 1 FROM chunks WHERE chunk_id = ?", (chunk_id,)).fetchone()
        return row is not None

    def search(self, query: str, top_k: int = 5) -> list[FulltextResult]:
        match_query = _match_query(query)
        if not match_query:
            return []
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT chunks.chunk_id, chunks.text, chunks.source_path, chunks.chunk_index,
                       bm25(chunks_fts) AS score
                FROM chunks_fts
                JOIN chunks ON chunks.rowid = chunks_fts.rowid
                WHERE chunks_fts MATCH ?
                ORDER BY score
                LIMIT ?
                """,
                (match_query, top_k),
            ).fetchall()
        return [
            FulltextResult(
                chunk_id=row["chunk_id"],
                text=row["text"],
                metadata={"source_path": row["source_path"], "chunk_index": row["chunk_index"]},
                score=float(row["score"]),
            )
            for row in rows
        ]

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chunks (
                    chunk_id TEXT PRIMARY KEY,
                    text TEXT NOT NULL,
                    source_path TEXT NOT NULL,
                    chunk_index TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts
                USING fts5(chunk_id UNINDEXED, text, content='chunks', content_rowid='rowid')
                """
            )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn


def _match_query(query: str) -> str:
    terms = re.findall(r"[\w\u4e00-\u9fff]+", query, flags=re.UNICODE)
    return " ".join(f'"{term}"' for term in terms)
