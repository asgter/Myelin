from __future__ import annotations

from datetime import datetime, timezone, timedelta
from io import StringIO
from pathlib import Path
import asyncio
import os
import tempfile
import unittest
from contextlib import redirect_stdout
import json
from unittest.mock import patch

from myelin import __main__ as cli
from myelin.config import Config
from myelin.consolidation import ConsolidationEngine, NightlyConsolidationScheduler
from myelin.export import export_graph, export_graph_html, export_search_results
from myelin.graph.models import KGEdge, KGEdgeType, KGNode, KGNodeType
from myelin.graph.store import GraphStore
from myelin.health import HealthMonitor
from myelin.ingest.store import VectorStore
from myelin.lifecycle import IncrementalIngestionTracker, memory_weight
from myelin.persona.store import PersonaStore
from myelin.providers import registry
from myelin.providers.base import ChatMessage, LLMProvider
from myelin.search import SearchResult


class FakeProvider:
    def __init__(self, config=None) -> None:
        pass

    async def embed(self, text: str) -> list[float]:
        return [float(len(text) % 997), float(sum(ord(ch) for ch in text) % 997)]


class FakeConsolidationLLM(LLMProvider):
    async def chat(self, messages: list[ChatMessage]) -> str:
        prompt = messages[-1].content
        if "Extract knowledge graph entities" in prompt:
            return '{"entities":[{"text":"Apollo Search","type":"PROJECT","confidence":0.96}]}'
        if "Extract demonstrated skills" in prompt:
            return (
                '{"evidence":[{"person":"Clara","skill":"systems inference",'
                '"evidence_text":"Clara connected review delays to dependency handoffs.","quality":0.91}]}'
            )
        if "Build a personality profile" in prompt:
            return (
                '{"decision_style":{"risk_preference":0.3,"data_drivenness":0.9,"speed":0.6,"collaboration":0.8},'
                '"communication":{"directness":0.7,"technical_depth":0.85,"assertiveness":0.6},'
                '"cognitive_biases":["confirmation_bias"]}'
            )
        if "Discover non-obvious" in prompt:
            return (
                '{"insights":[{"content":"Review delays are tied to dependency handoffs.",'
                '"source_claims":["Delay came from dependency issue"],"confidence":0.86}]}'
            )
        return "{}"


class Stage4AndCliTests(unittest.TestCase):
    def test_consolidation_scheduler_uses_default_two_am(self) -> None:
        scheduler = NightlyConsolidationScheduler(ConsolidationEngine(), 2, 0)
        self.assertEqual(scheduler.describe(), "Nightly consolidation scheduled at 02:00")

    def test_consolidation_scheduler_can_start_and_stop(self) -> None:
        scheduler = NightlyConsolidationScheduler(ConsolidationEngine(), 2, 0)
        built = scheduler.build()
        built.start()
        self.assertTrue(built.running)
        built.shutdown(wait=False)

    def test_cli_consolidate_start_keeps_scheduler_running_until_interrupted(self) -> None:
        events: list[str] = []

        class FakeBuiltScheduler:
            def __init__(self) -> None:
                self.running = False

            def start(self) -> None:
                self.running = True
                events.append("start")

            def shutdown(self, wait: bool = False) -> None:
                self.running = False
                events.append(f"shutdown:{wait}")

        class FakeNightlyScheduler:
            def __init__(self, engine, hour: int, minute: int) -> None:
                pass

            def build(self):
                return FakeBuiltScheduler()

            def describe(self) -> str:
                return "Nightly consolidation scheduled at 02:00"

        def stop_loop(seconds: int) -> None:
            raise KeyboardInterrupt()

        with patch.object(cli, "NightlyConsolidationScheduler", FakeNightlyScheduler), patch("time.sleep", side_effect=stop_loop):
            output = StringIO()
            with redirect_stdout(output):
                cli.consolidate_start()
        rendered = output.getvalue()
        self.assertIn("Nightly consolidation scheduled at 02:00", rendered)
        self.assertIn("Press Ctrl+C to stop.", rendered)
        self.assertEqual(events, ["start", "shutdown:False"])

    def test_consolidation_pipeline_populates_graph_personas_and_report(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data_dir = Path(__file__).resolve().parents[1] / "examples" / "effect_validation"
            graph_store = GraphStore(root / "graph.db")
            persona_store = PersonaStore(root / "personas.db")
            report = asyncio.run(
                ConsolidationEngine(data_dir=data_dir, graph_store=graph_store, persona_store=persona_store).consolidate()
            )
            self.assertEqual(report.files_processed, 8)
            self.assertGreater(report.relations, 0)
            self.assertGreater(report.facts_verified, 0)
            self.assertGreater(report.skills, 0)
            self.assertIn("Alice", persona_store.list())
            self.assertGreater(graph_store.graph.number_of_nodes(), 0)

    def test_consolidation_wires_llm_provider_into_depth_modules(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data_dir = root / "data"
            data_dir.mkdir()
            (data_dir / "note.md").write_text(
                "Claim: Delay came from dependency issue\nClara coordinated review dependency handoffs.",
                encoding="utf-8",
            )
            graph_store = GraphStore(root / "graph.db")
            persona_store = PersonaStore(root / "personas.db")
            report = asyncio.run(
                ConsolidationEngine(
                    data_dir=data_dir,
                    graph_store=graph_store,
                    persona_store=persona_store,
                    llm_provider=FakeConsolidationLLM(),
                ).consolidate()
            )
            self.assertGreater(report.skills, 0)
            self.assertGreater(report.insights, 0)
            self.assertIn("Clara", persona_store.list())
            self.assertTrue(any(data.get("name") == "Apollo Search" for _, data in graph_store.graph.nodes(data=True)))

    def test_cli_consolidate_run_outputs_report(self) -> None:
        data_dir = Path(__file__).resolve().parents[1] / "examples" / "effect_validation"
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch.dict(os.environ, {"MYELIN_DB_DIR": str(Path(temp_dir) / "db")}, clear=False):
                output = StringIO()
                with redirect_stdout(output):
                    cli.consolidate_run(data_dir)
                rendered = output.getvalue()
                self.assertIn("Consolidation complete:", rendered)
                self.assertIn("files=8", rendered)

    def test_incremental_tracker_and_weight_decay(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            path = root / "note.md"
            path.write_text("a", encoding="utf-8")
            tracker = IncrementalIngestionTracker(root / "state.db")
            self.assertTrue(tracker.has_changed(path))
            tracker.mark_ingested(path)
            self.assertFalse(tracker.has_changed(path))
            path.write_text("changed", encoding="utf-8")
            self.assertTrue(tracker.has_changed(path))
            self.assertLess(
                memory_weight(datetime.now(timezone.utc) - timedelta(days=700)),
                memory_weight(datetime.now(timezone.utc)),
            )

    def test_health_monitor_reports_provider_storage_and_degradation(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch.dict(os.environ, {"MYELIN_DB_DIR": str(Path(temp_dir) / "db")}, clear=False):
                report = HealthMonitor(Config()).report()
                self.assertGreaterEqual(report.storage_bytes, 0)
                self.assertEqual(report.embedding_provider, "ollama")
                self.assertTrue(report.degradation)

    def test_health_monitor_counts_graph_rows_without_loading_graph(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            db_dir = root / "db"
            graph_store = GraphStore(db_dir / "graph.db")
            graph_store.add_node(KGNode("person:alice", KGNodeType.PERSON, "Alice", {}))
            graph_store.add_node(KGNode("concept:search", KGNodeType.CONCEPT, "Search", {}))
            graph_store.add_edge(KGEdge("person:alice", "concept:search", KGEdgeType.EXPERT_IN, {}))
            with patch.dict(os.environ, {"MYELIN_DB_DIR": str(db_dir)}, clear=False), patch("myelin.health.sqlite3.connect", wraps=__import__("sqlite3").connect) as mocked_connect:
                report = HealthMonitor(Config()).report()
            self.assertEqual(report.graph_nodes, 2)
            self.assertEqual(report.graph_edges, 1)
            self.assertGreaterEqual(mocked_connect.call_count, 1)

    def test_cli_import_query_status_with_fake_provider(self) -> None:
        registry.register_embedding("fake-test", FakeProvider)
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data = root / "data"
            data.mkdir()
            (data / "note.md").write_text("test memory for myelin query", encoding="utf-8")
            env = {
                "MYELIN_DB_DIR": str(root / "db"),
                "MYELIN_EMBEDDING_PROVIDER": "fake-test",
            }
            with patch.dict(os.environ, env, clear=False):
                cli._clear_store_cache()
                output = StringIO()
                with patch.object(cli, "VectorStore", lambda db_dir: VectorStore(db_dir, use_chroma=False)):
                    with redirect_stdout(output):
                        cli.import_files(data)
                        cli.query("test", top_k=1)
                        cli.status()
                rendered = output.getvalue()
                self.assertIn("Imported 1 files and 1 chunks.", rendered)
                self.assertIn("test memory for myelin query", rendered)
                self.assertIn("storage_bytes=", rendered)
                cli._clear_store_cache()

    def test_cli_reuses_query_store_instances_by_path(self) -> None:
        registry.register_embedding("fake-test", FakeProvider)
        created = {"vector": 0, "fts": 0}

        class CountingVectorStore:
            def __init__(self, db_dir) -> None:
                created["vector"] += 1

            def search(self, embedding, top_k=5):
                return []

        class CountingFTSStore:
            def __init__(self, db_path) -> None:
                created["fts"] += 1

            def search(self, query, top_k=5):
                return []

        with tempfile.TemporaryDirectory() as temp_dir:
            env = {
                "MYELIN_DB_DIR": str(Path(temp_dir) / "db"),
                "MYELIN_EMBEDDING_PROVIDER": "fake-test",
            }
            with patch.dict(os.environ, env, clear=False):
                cli._clear_store_cache()
                with patch.object(cli, "VectorStore", CountingVectorStore), patch.object(cli, "FTSStore", CountingFTSStore):
                    output = StringIO()
                    with redirect_stdout(output):
                        cli.query("test", top_k=1)
                        cli.query("test again", top_k=1)
                self.assertEqual(created["vector"], 1)
                self.assertEqual(created["fts"], 1)
                cli._clear_store_cache()

    def test_export_graph_and_search_results_to_json(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            graph_store = GraphStore(root / "graph.db")
            graph_store.add_node(KGNode("person:alice", KGNodeType.PERSON, "Alice", {"confidence": "0.9"}))
            graph_store.add_node(KGNode("concept:search", KGNodeType.CONCEPT, "Search", {}))
            graph_store.add_edge(KGEdge("person:alice", "concept:search", KGEdgeType.EXPERT_IN, {"source": "test"}))

            graph_path = export_graph(graph_store, root / "graph.json")
            graph_payload = json.loads(graph_path.read_text(encoding="utf-8"))
            self.assertEqual(graph_payload["nodes"][0]["id"], "concept:search")
            self.assertEqual(graph_payload["edges"][0]["type"], "EXPERT_IN")

            search_path = export_search_results(
                [SearchResult("chunk1", "Alice knows search", "vector", 0.7, {"source_path": "note.md"})],
                root / "query.json",
            )
            search_payload = json.loads(search_path.read_text(encoding="utf-8"))
            self.assertEqual(search_payload["results"][0]["result_id"], "chunk1")

    def test_export_graph_html_contains_embedded_visualization(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            graph_store = GraphStore(root / "graph.db")
            graph_store.add_node(KGNode("person:alice", KGNodeType.PERSON, "Alice", {"confidence": "0.9"}))
            graph_store.add_node(KGNode("concept:search", KGNodeType.CONCEPT, "Search", {}))
            graph_store.add_edge(KGEdge("person:alice", "concept:search", KGEdgeType.EXPERT_IN, {"source": "test"}))

            html_path = export_graph_html(graph_store, root / "graph.html")
            html_text = html_path.read_text(encoding="utf-8")
            self.assertIn("<svg id=\"graph\"", html_text)
            self.assertIn("application/json", html_text)
            self.assertIn("Alice", html_text)
            self.assertIn("EXPERT_IN", html_text)
            self.assertIn("Filter nodes or edges", html_text)

    def test_cli_export_graph_html_writes_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            db_dir = root / "db"
            graph_store = GraphStore(db_dir / "graph.db")
            graph_store.add_node(KGNode("person:alice", KGNodeType.PERSON, "Alice", {}))
            output_path = root / "graph.html"
            with patch.dict(os.environ, {"MYELIN_DB_DIR": str(db_dir)}, clear=False):
                output = StringIO()
                with redirect_stdout(output):
                    cli.export_graph_html_command(output_path)
            self.assertTrue(output_path.exists())
            self.assertIn("Exported graph visualization", output.getvalue())
            self.assertIn("Alice", output_path.read_text(encoding="utf-8"))

    def test_cli_export_query_writes_json_file(self) -> None:
        registry.register_embedding("fake-test", FakeProvider)
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data = root / "data"
            data.mkdir()
            (data / "note.md").write_text("exportable test memory", encoding="utf-8")
            output_path = root / "query_export.json"
            env = {
                "MYELIN_DB_DIR": str(root / "db"),
                "MYELIN_EMBEDDING_PROVIDER": "fake-test",
            }
            with patch.dict(os.environ, env, clear=False):
                cli._clear_store_cache()
                output = StringIO()
                with patch.object(cli, "VectorStore", lambda db_dir: VectorStore(db_dir, use_chroma=False)):
                    with redirect_stdout(output):
                        cli.import_files(data)
                        cli.export_query_command("test", output_path, top_k=1)
                payload = json.loads(output_path.read_text(encoding="utf-8"))
                self.assertEqual(len(payload["results"]), 1)
                self.assertIn("exportable test memory", payload["results"][0]["text"])
                self.assertIn("Exported 1 query results", output.getvalue())
                cli._clear_store_cache()

    def test_cli_user_friendly_errors(self) -> None:
        with self.assertRaisesRegex(SystemExit, "path does not exist"):
            cli.import_files(Path("missing-file.md"))
        with self.assertRaisesRegex(SystemExit, "question must not be empty"):
            cli.query("   ")
        with patch.dict(os.environ, {"MYELIN_EMBEDDING_PROVIDER": "missing-provider"}, clear=False):
            with self.assertRaisesRegex(SystemExit, "Unknown embedding provider"):
                cli.query("hello")


if __name__ == "__main__":
    unittest.main()
