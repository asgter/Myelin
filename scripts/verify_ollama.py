from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
import tempfile
import sys

import httpx

from myelin.config import Config
from myelin.ingest.fts_store import FTSStore
from myelin.ingest.pipeline import IngestionPipeline
from myelin.ingest.store import VectorStore
from myelin.providers import registry
from myelin.search import HybridSearchEngine


async def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Myelin with a real Ollama embedding provider.")
    parser.add_argument("--sample-text", default="Myelin real Ollama validation memory.")
    parser.add_argument("--timeout", type=float, default=30.0, help="HTTP timeout in seconds for Ollama calls.")
    parser.add_argument("--pull-command", action="store_true", help="Print the exact ollama pull command for the configured model.")
    args = parser.parse_args()

    config = Config()
    if args.pull_command:
        print(f"ollama pull {config.embedding_model}")

    ok = await _check_ollama(config, timeout=args.timeout)
    if not ok:
        return 2

    provider_cls = registry.get_embedding(config.embedding_provider)
    provider = provider_cls(config)
    try:
        await provider.embed("health check")
    except Exception as error:
        print(
            f"SKIP: Ollama embedding probe failed for model '{config.embedding_model}': "
            f"{type(error).__name__}: {error}",
            file=sys.stderr,
        )
        print(f"Check model readiness or run: ollama pull {config.embedding_model}", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        sample = root / "sample.md"
        sample.write_text(args.sample_text, encoding="utf-8")
        db_dir = root / "db"
        vector_store = VectorStore(db_dir, use_chroma=False)
        fts_store = FTSStore(db_dir / "fulltext.db")
        pipeline = IngestionPipeline(provider, vector_store, fts_store)
        chunks = await pipeline.ingest_file(sample)
        query_embedding = await provider.embed("Ollama validation")
        results = HybridSearchEngine(vector_store, fts_store).search("Ollama validation", query_embedding, top_k=1)

    if chunks < 1 or not results:
        print("FAIL: Ollama validation failed: import/query produced no result.", file=sys.stderr)
        return 1
    print("PASS: Ollama validation passed: real embedding import/query succeeded.")
    return 0


async def _check_ollama(config: Config, timeout: float) -> bool:
    try:
        async with httpx.AsyncClient(base_url=config.embedding_base_url, timeout=timeout) as client:
            tags = await client.get("/api/tags")
            tags.raise_for_status()
            models = {item.get("name", "").split(":")[0] for item in tags.json().get("models", [])}
    except Exception as error:
        print(f"SKIP: Ollama is unavailable at {config.embedding_base_url}: {type(error).__name__}: {error}", file=sys.stderr)
        print("Start Ollama first, then rerun this script.", file=sys.stderr)
        return False

    if config.embedding_model not in models:
        print(f"SKIP: Ollama model '{config.embedding_model}' is not installed.", file=sys.stderr)
        print(f"Run: ollama pull {config.embedding_model}", file=sys.stderr)
        return False
    return True


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
