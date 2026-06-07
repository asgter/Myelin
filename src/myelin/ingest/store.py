from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import math
import sqlite3
from typing import Any


Embedding = list[float]


@dataclass(frozen=True)
class VectorResult:
    chunk_id: str
    text: str
    metadata: dict[str, str]
    score: float


class VectorStore:
    def __init__(
        self,
        db_dir: str | Path,
        collection_name: str = "myelin_chunks",
        use_chroma: bool = True,
    ) -> None:
        self.db_dir = Path(db_dir)
        self.db_dir.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection_name
        self.use_chroma = use_chroma
        self.sqlite_path = self.db_dir / "vectors.db"
        if not self.use_chroma:
            self._init_schema()
        self._collection = self._init_chroma() if use_chroma else None

    def add(
        self,
        chunk_id: str,
        text: str,
        embedding: Embedding,
        metadata: dict[str, str] | None = None,
    ) -> None:
        metadata = metadata or {}
        if not self.use_chroma:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO vectors(chunk_id, text, embedding, metadata)
                    VALUES (?, ?, ?, ?)
                    """,
                    (chunk_id, text, json.dumps(embedding), json.dumps(metadata)),
                )

        if self._collection is not None:
            self._collection.upsert(
                ids=[chunk_id],
                documents=[text],
                embeddings=[embedding],
                metadatas=[metadata],
            )

    def exists(self, chunk_id: str) -> bool:
        if self._collection is not None:
            try:
                result = self._collection.get(ids=[chunk_id], include=[])
            except Exception:
                return False
            return bool(result.get("ids"))
        with self._connect() as conn:
            row = conn.execute("SELECT 1 FROM vectors WHERE chunk_id = ?", (chunk_id,)).fetchone()
        return row is not None

    def search(self, embedding: Embedding, top_k: int = 5) -> list[VectorResult]:
        if self._collection is not None:
            return self._search_chroma(embedding, top_k)
        return self._search_sqlite(embedding, top_k)

    def _search_chroma(self, embedding: Embedding, top_k: int) -> list[VectorResult]:
        result = self._collection.query(query_embeddings=[embedding], n_results=top_k)
        ids = result.get("ids", [[]])[0]
        documents = result.get("documents", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]
        return [
            VectorResult(
                chunk_id=str(chunk_id),
                text=str(document),
                metadata={str(key): str(value) for key, value in (metadata or {}).items()},
                score=1.0 - float(distance),
            )
            for chunk_id, document, metadata, distance in zip(ids, documents, metadatas, distances)
        ]

    def _search_sqlite(self, embedding: Embedding, top_k: int) -> list[VectorResult]:
        with self._connect() as conn:
            rows = conn.execute("SELECT chunk_id, text, embedding, metadata FROM vectors").fetchall()

        results: list[VectorResult] = []
        for row in rows:
            stored_embedding = [float(value) for value in json.loads(row["embedding"])]
            score = _cosine_similarity(embedding, stored_embedding)
            metadata = {str(key): str(value) for key, value in json.loads(row["metadata"]).items()}
            results.append(
                VectorResult(
                    chunk_id=row["chunk_id"],
                    text=row["text"],
                    metadata=metadata,
                    score=score,
                )
            )
        return sorted(results, key=lambda item: item.score, reverse=True)[:top_k]

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS vectors (
                    chunk_id TEXT PRIMARY KEY,
                    text TEXT NOT NULL,
                    embedding TEXT NOT NULL,
                    metadata TEXT NOT NULL
                )
                """
            )

    def _init_chroma(self) -> Any | None:
        try:
            import chromadb
        except ModuleNotFoundError:
            return None
        client = chromadb.PersistentClient(path=str(self.db_dir / "chroma"))
        return client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.sqlite_path)
        conn.row_factory = sqlite3.Row
        return conn


def _cosine_similarity(left: Embedding, right: Embedding) -> float:
    if len(left) != len(right) or not left:
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    return dot / (left_norm * right_norm)
