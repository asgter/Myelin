from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Protocol

from myelin.ingest.chunker import TextChunker
from myelin.ingest.fts_store import FTSStore
from myelin.ingest.parser import FileParser
from myelin.ingest.store import VectorStore
from myelin.runtime import run_sync


class EmbeddingBackend(Protocol):
    async def embed(self, text: str) -> list[float]:
        ...


@dataclass(frozen=True)
class IngestionResult:
    files_processed: int
    chunks: int
    errors: tuple[str, ...] = ()


class IngestionPipeline:
    max_file_size_bytes = 100 * 1024 * 1024

    def __init__(
        self,
        embedding_provider: EmbeddingBackend,
        vector_store: VectorStore,
        fts_store: FTSStore,
        parser: FileParser | None = None,
        chunker: TextChunker | None = None,
    ) -> None:
        self.embedding_provider = embedding_provider
        self.vector_store = vector_store
        self.fts_store = fts_store
        self.parser = parser or FileParser()
        self.chunker = chunker or TextChunker()

    async def ingest_file(self, file_path: str | Path) -> int:
        path = Path(file_path)
        if path.stat().st_size > self.max_file_size_bytes:
            raise ValueError(f"File exceeds 100MB limit: {path}")
        document = self.parser.parse(file_path)
        chunks = self.chunker.chunk(document.text)
        added = 0
        for chunk in chunks:
            content_hash = _content_hash(chunk.text)
            chunk_id = _chunk_id(content_hash)
            if self.vector_store.exists(chunk_id) and self.fts_store.exists(chunk_id):
                continue
            metadata = {
                **document.metadata,
                "chunk_index": str(chunk.index),
                "token_count": str(chunk.token_count),
                "content_hash": content_hash,
            }
            embedding = await self.embedding_provider.embed(chunk.text)
            self.vector_store.add(chunk_id, chunk.text, embedding, metadata)
            self.fts_store.add(chunk_id, chunk.text, metadata)
            added += 1
        return added

    async def ingest_directory(self, dir_path: str | Path) -> IngestionResult:
        root = Path(dir_path)
        files_processed = 0
        chunk_count = 0
        errors: list[str] = []
        for path in sorted(item for item in root.rglob("*") if item.is_file()):
            if path.suffix.lower() not in {".txt", ".md"}:
                errors.append(f"Skipped unsupported file: {path}")
                continue
            try:
                file_chunks, file_errors = await self._ingest_file_recovering(path)
                chunk_count += file_chunks
                errors.extend(file_errors)
                files_processed += 1
            except Exception as error:
                errors.append(f"{path}: {error}")
        return IngestionResult(files_processed=files_processed, chunks=chunk_count, errors=tuple(errors))

    def ingest_file_sync(self, file_path: str | Path) -> int:
        return run_sync(self.ingest_file(file_path))

    def ingest_directory_sync(self, dir_path: str | Path) -> IngestionResult:
        return run_sync(self.ingest_directory(dir_path))

    async def _ingest_file_recovering(self, file_path: Path) -> tuple[int, list[str]]:
        if file_path.stat().st_size > self.max_file_size_bytes:
            return 0, [f"{file_path}: File exceeds 100MB limit"]
        document = self.parser.parse(file_path)
        chunks = self.chunker.chunk(document.text)
        added = 0
        errors: list[str] = []
        for chunk in chunks:
            try:
                content_hash = _content_hash(chunk.text)
                chunk_id = _chunk_id(content_hash)
                if self.vector_store.exists(chunk_id) and self.fts_store.exists(chunk_id):
                    continue
                metadata = {
                    **document.metadata,
                    "chunk_index": str(chunk.index),
                    "token_count": str(chunk.token_count),
                    "content_hash": content_hash,
                }
                embedding = await self.embedding_provider.embed(chunk.text)
                self.vector_store.add(chunk_id, chunk.text, embedding, metadata)
                self.fts_store.add(chunk_id, chunk.text, metadata)
                added += 1
            except Exception as error:
                errors.append(f"{file_path} chunk {chunk.index}: {error}")
        return added, errors


def _chunk_id(content_hash: str) -> str:
    return f"chunk:{content_hash}"


def _content_hash(text: str) -> str:
    normalized = "\n".join(line.strip() for line in text.strip().splitlines() if line.strip())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
