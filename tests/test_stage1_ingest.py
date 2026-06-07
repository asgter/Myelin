from __future__ import annotations

import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from myelin.config import Config
from myelin.json_utils import loads_json_object
from myelin.ingest.chunker import TextChunker
from myelin.ingest.fts_store import FTSStore
from myelin.ingest.parser import FileParser, ParsedDocument
from myelin.ingest.pipeline import IngestionPipeline
from myelin.ingest.store import VectorStore
from myelin.providers import AnthropicProvider, OllamaProvider, registry
from myelin.providers.base import ChatMessage, EmbeddingProvider, LLMProvider, ProviderRegistry


class FakeEmbedder:
    async def embed(self, text: str) -> list[float]:
        return [float(len(text)), float(sum(ord(ch) for ch in text) % 1000)]


class FailingOnBadEmbedder:
    async def embed(self, text: str) -> list[float]:
        if "bad chunk" in text:
            raise RuntimeError("embedding failed")
        return [float(len(text)), 1.0]


class DummyLLM(LLMProvider):
    async def chat(self, messages):
        return "ok"


class DummyEmbedding(EmbeddingProvider):
    async def embed(self, text: str) -> list[float]:
        return [1.0]


class Stage1Tests(unittest.TestCase):
    def test_config_defaults_and_env_override(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch.dict("os.environ", {"MYELIN_LLM_PROVIDER": "test"}, clear=False):
                config = Config()
                self.assertEqual(config.llm_provider, "test")
                self.assertEqual(config.embedding_provider, "ollama")
                self.assertEqual(config.consolidation_hour, 2)
                self.assertFalse(getattr(Config, "__dataclass_params__").frozen)

    def test_config_reads_anthropic_env_without_persisting_secret(self) -> None:
        env = {
            "ANTHROPIC_AUTH_TOKEN": "secret-test-token",
            "ANTHROPIC_BASE_URL": "https://api.deepseek.com/anthropic",
            "ANTHROPIC_MODEL": "deepseek-v4-flash",
        }
        with patch.dict("os.environ", env, clear=False):
            config = Config()
            self.assertEqual(config.llm_api_key, "secret-test-token")
            self.assertEqual(config.llm_base_url, "https://api.deepseek.com/anthropic")
            self.assertEqual(config.llm_model, "deepseek-v4-flash")

    def test_provider_registry_returns_ollama_and_custom_providers(self) -> None:
        self.assertIs(registry.get_llm("ollama"), OllamaProvider)
        self.assertIs(registry.get_llm("anthropic"), AnthropicProvider)
        local = ProviderRegistry()
        local.register_llm("dummy", DummyLLM)
        local.register_embedding("dummy", DummyEmbedding)
        self.assertIs(local.get_llm("dummy"), DummyLLM)
        self.assertIs(local.get_embedding("dummy"), DummyEmbedding)

    def test_anthropic_provider_parses_messages_response(self) -> None:
        captured = {}

        class FakeResponse:
            def raise_for_status(self) -> None:
                return

            def json(self) -> dict[str, object]:
                return {"content": [{"type": "text", "text": "reasoned answer"}]}

        class FakeAsyncClient:
            def __init__(self, *args, **kwargs) -> None:
                captured["base_url"] = kwargs.get("base_url")
                captured["headers"] = kwargs.get("headers")

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb) -> None:
                return None

            async def post(self, path: str, json: dict[str, object]) -> FakeResponse:
                captured["path"] = path
                captured["payload"] = json
                return FakeResponse()

        env = {
            "MYELIN_LLM_PROVIDER": "anthropic",
            "ANTHROPIC_AUTH_TOKEN": "secret-test-token",
            "ANTHROPIC_BASE_URL": "https://api.deepseek.com/anthropic",
            "ANTHROPIC_MODEL": "deepseek-v4-flash",
        }
        with patch.dict("os.environ", env, clear=False), patch("httpx.AsyncClient", FakeAsyncClient):
            result = asyncio.run(
                AnthropicProvider(Config()).chat(
                    [
                        ChatMessage("system", "system prompt"),
                        ChatMessage("user", "hello"),
                    ]
                )
            )
        self.assertEqual(result, "reasoned answer")
        self.assertEqual(captured["base_url"], "https://api.deepseek.com/anthropic")
        self.assertEqual(captured["path"], "/v1/messages")
        self.assertEqual(captured["payload"]["model"], "deepseek-v4-flash")
        self.assertEqual(captured["payload"]["system"], "system prompt")
        self.assertNotIn("Authorization", captured["headers"])
        self.assertEqual(captured["headers"]["x-api-key"], "secret-test-token")

    def test_shared_json_loader_extracts_object(self) -> None:
        payload = loads_json_object('prefix {"a": 1, "b": "x"} suffix')
        self.assertEqual(payload["a"], 1)
        self.assertEqual(payload["b"], "x")

    def test_parser_reads_markdown_and_chunker_splits_text(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "note.md"
            path.write_text("Title\n\n" + "word " * 700, encoding="utf-8")
            document = FileParser().parse(path)
            self.assertIsInstance(document, ParsedDocument)
            chunks = TextChunker(max_tokens=128).chunk(document.text)
            self.assertGreater(len(chunks), 1)

    def test_vector_and_fulltext_store_search(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            vector_store = VectorStore(root / "vectors", use_chroma=False)
            vector_store.add("a", "alpha memory", [1.0, 0.0], {"source_path": "a.md", "chunk_index": "0"})
            vector_store.add("b", "beta memory", [0.0, 1.0], {"source_path": "b.md", "chunk_index": "0"})
            self.assertEqual(vector_store.search([0.9, 0.1], top_k=1)[0].chunk_id, "a")

            fts_store = FTSStore(root / "fulltext.db")
            fts_store.add("a", "alpha memory", {"source_path": "a.md", "chunk_index": "0"})
            self.assertEqual(fts_store.search("alpha", top_k=1)[0].chunk_id, "a")

    def test_vector_store_without_chroma_only_uses_sqlite_backend(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            vector_store = VectorStore(root / "vectors", use_chroma=False)
            vector_store.add("a", "alpha memory", [1.0, 0.0], {"source_path": "a.md"})
            self.assertTrue((root / "vectors" / "vectors.db").exists())
            self.assertFalse((root / "vectors" / "chroma").exists())

    def test_fulltext_search_sanitizes_natural_language_query_syntax(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            fts_store = FTSStore(Path(temp_dir) / "fulltext.db")
            fts_store.add("a", 'alpha: memory with "quoted" (retrieval) and 中文标点', {"source_path": "a.md"})
            self.assertEqual(fts_store.search('alpha: "quoted" (retrieval)?', top_k=1)[0].chunk_id, "a")
            self.assertEqual(fts_store.search("中文标点：", top_k=1)[0].chunk_id, "a")
            self.assertEqual(fts_store.search('"" : () ?', top_k=1), [])

    def test_pipeline_ingests_file_and_reports_directory_errors(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data = root / "data"
            data.mkdir()
            (data / "note.md").write_text("hello myelin", encoding="utf-8")
            (data / "raw.bin").write_bytes(b"\x00\x01")

            pipeline = IngestionPipeline(
                FakeEmbedder(),
                VectorStore(root / "vectors", use_chroma=False),
                FTSStore(root / "fulltext.db"),
            )
            result = pipeline.ingest_directory_sync(data)
            self.assertEqual(result.files_processed, 1)
            self.assertEqual(result.chunks, 1)
            self.assertEqual(len(result.errors), 1)

    def test_pipeline_deduplicates_reimported_content(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            path = root / "note.md"
            path.write_text("same content", encoding="utf-8")
            pipeline = IngestionPipeline(
                FakeEmbedder(),
                VectorStore(root / "vectors", use_chroma=False),
                FTSStore(root / "fulltext.db"),
            )
            self.assertEqual(pipeline.ingest_file_sync(path), 1)
            self.assertEqual(pipeline.ingest_file_sync(path), 0)

    def test_directory_import_recovers_from_failed_chunk(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data = root / "data"
            data.mkdir()
            (data / "note.md").write_text("good chunk\n\nbad chunk\n\nsecond good chunk", encoding="utf-8")
            pipeline = IngestionPipeline(
                FailingOnBadEmbedder(),
                VectorStore(root / "vectors", use_chroma=False),
                FTSStore(root / "fulltext.db"),
                chunker=TextChunker(max_tokens=2),
            )
            result = pipeline.ingest_directory_sync(data)
            self.assertEqual(result.files_processed, 1)
            self.assertGreaterEqual(result.chunks, 1)
            self.assertTrue(any("embedding failed" in error for error in result.errors))
            self.assertTrue(pipeline.fts_store.search("good", top_k=5))

    def test_single_file_import_remains_strict_on_failed_chunk(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            path = root / "note.md"
            path.write_text("good chunk\n\nbad chunk", encoding="utf-8")
            pipeline = IngestionPipeline(
                FailingOnBadEmbedder(),
                VectorStore(root / "vectors", use_chroma=False),
                FTSStore(root / "fulltext.db"),
                chunker=TextChunker(max_tokens=2),
            )
            with self.assertRaisesRegex(RuntimeError, "embedding failed"):
                pipeline.ingest_file_sync(path)


if __name__ == "__main__":
    unittest.main()
