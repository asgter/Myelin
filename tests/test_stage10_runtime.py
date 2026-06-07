from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from myelin import __main__ as cli
from myelin.consolidation import ConsolidationEngine, NightlyConsolidationScheduler
from myelin.ingest.fts_store import FTSStore
from myelin.ingest.pipeline import IngestionPipeline
from myelin.ingest.store import VectorStore
from myelin.runtime import run_sync


class FakeEmbedder:
    async def embed(self, text: str) -> list[float]:
        return [float(len(text)), 1.0]


class RuntimeTests(unittest.TestCase):
    def test_run_sync_executes_awaitable(self) -> None:
        async def sample() -> str:
            return "ok"

        self.assertEqual(run_sync(sample()), "ok")

    def test_ingestion_pipeline_sync_methods_use_runtime_bridge(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            file_path = root / "note.md"
            file_path.write_text("runtime bridge content", encoding="utf-8")
            pipeline = IngestionPipeline(
                FakeEmbedder(),
                VectorStore(root / "db", use_chroma=False),
                FTSStore(root / "fulltext.db"),
            )
            with patch("myelin.ingest.pipeline.run_sync", side_effect=run_sync) as mocked:
                chunks = pipeline.ingest_file_sync(file_path)
                self.assertGreaterEqual(chunks, 1)
                self.assertGreaterEqual(mocked.call_count, 1)

    def test_scheduler_run_once_uses_runtime_bridge(self) -> None:
        def fake_run_sync(awaitable):
            awaitable.close()
            return "report"

        with patch("myelin.consolidation.run_sync", side_effect=fake_run_sync) as mocked:
            scheduler = NightlyConsolidationScheduler(ConsolidationEngine())
            result = scheduler.run_once()
            self.assertEqual(result, "report")
            self.assertEqual(mocked.call_count, 1)

    def test_cli_embed_bridge_uses_runtime_helper(self) -> None:
        with patch("myelin.__main__.run_sync", side_effect=run_sync) as mocked:
            result = cli._run_embed(FakeEmbedder(), "hello")
            self.assertEqual(result, [5.0, 1.0])
            self.assertEqual(mocked.call_count, 1)


if __name__ == "__main__":
    unittest.main()
