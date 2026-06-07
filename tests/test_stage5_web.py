from __future__ import annotations

import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from myelin.config import Config
from myelin.graph.models import KGEdge, KGEdgeType, KGNode, KGNodeType
from myelin.graph.store import GraphStore
from myelin.ingest.fts_store import FTSStore
from myelin.ingest.store import VectorStore
from myelin.persona.profile import CommPattern, DecisionStyle, PersonalityProfile
from myelin.persona.store import PersonaStore
from myelin.providers import registry
from myelin.web import (
    build_dashboard_state,
    build_explanation,
    remove_runtime_metadata,
    render_dashboard,
    render_graph_preview,
    render_persona_detail,
    runtime_metadata,
    search_memory,
    search_memory_results,
    serve,
    write_runtime_metadata,
)


class FakeWebEmbedder:
    def __init__(self, config=None) -> None:
        pass

    async def embed(self, text: str) -> list[float]:
        return [float(len(text)), 1.0]


class BrokenWebEmbedder:
    def __init__(self, config=None) -> None:
        pass

    async def embed(self, text: str) -> list[float]:
        raise RuntimeError("embedding unavailable")


class WebTests(unittest.TestCase):
    def test_dashboard_state_includes_status_graph_and_personas(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config = _config(Path(temp_dir))
            graph_store = GraphStore(config.db_dir / "graph.db")
            graph_store.add_node(KGNode("person:alice", KGNodeType.PERSON, "Alice", {}))
            graph_store.add_node(KGNode("concept:search", KGNodeType.CONCEPT, "Search", {}))
            graph_store.add_edge(KGEdge("person:alice", "concept:search", KGEdgeType.EXPERT_IN, {}))
            PersonaStore(config.db_dir / "personas.db").save(_profile("Alice"), "person:alice")

            state = build_dashboard_state(config)
            self.assertEqual(state["health"]["graph_nodes"], 2)
            self.assertEqual(state["graph"]["edge_count"], 1)
            self.assertEqual(state["personas"], ["Alice"])

    def test_dashboard_html_renders_search_results(self) -> None:
        html = render_dashboard(
            {
                "health": {
                    "db_dir": "db",
                    "storage_bytes": 1,
                    "llm_provider": "ollama",
                    "embedding_provider": "ollama",
                    "graph_nodes": 1,
                    "graph_edges": 0,
                    "degradation": "",
                },
                "graph": {"nodes": [{"name": "Alice", "type": "PERSON"}], "edges": [], "node_count": 1, "edge_count": 0},
                "personas": ["Alice"],
            },
            "query",
            [{"id": "chunk1", "text": "search result", "score": 0.2, "metadata": {}, "channel": "fulltext"}],
            {"question": "query", "steps": [{"premise": "search result", "conclusion": "Alice is relevant", "evidence_chunk_ids": ["chunk1"]}], "final_conclusion": "Alice is relevant"},
            explain_enabled=True,
        )
        self.assertIn("Myelin Workspace", html)
        self.assertIn("search result", html)
        self.assertIn("Alice", html)
        self.assertIn("Explanation", html)
        self.assertIn("channel=fulltext", html)

    def test_persona_detail_renders_profile(self) -> None:
        html = render_persona_detail(
            "Alice",
            {
                "person": "Alice",
                "decision_style": {"risk_preference": 0.3, "data_drivenness": 0.9, "speed": 0.7, "collaboration": 0.8},
                "communication": {"directness": 0.6, "technical_depth": 0.8, "assertiveness": 0.5},
                "cognitive_biases": ["confirmation_bias"],
            },
        )
        self.assertIn("Alice", html)
        self.assertIn("Decision Style", html)
        self.assertIn("confirmation_bias", html)

    def test_graph_preview_wraps_exported_html(self) -> None:
        html = render_graph_preview("<html><body>graph body</body></html>")
        self.assertIn("Graph Preview", html)
        self.assertIn("iframe", html)
        self.assertIn("graph body", html)

    def test_web_server_serves_dashboard_and_json_apis(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config = _config(Path(temp_dir))
            graph_store = GraphStore(config.db_dir / "graph.db")
            graph_store.add_node(KGNode("person:alice", KGNodeType.PERSON, "Alice", {}))
            PersonaStore(config.db_dir / "personas.db").save(_profile("Alice"), "person:alice")
            FTSStore(config.db_dir / "fulltext.db").add("chunk1", "Alice search memory", {"source_path": "note.md"})
            VectorStore(config.db_dir, use_chroma=False).add("chunk1", "Alice search memory", [19.0, 1.0], {"source_path": "note.md"})
            server = serve(config, port=_free_port())
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                host, port = server.server_address
                root = _read(f"http://{host}:{port}/?q=Alice&explain=1")
                self.assertIn("Alice search memory", root)
                self.assertIn("Explanation", root)
                ready = json.loads(_read(f"http://{host}:{port}/api/ready"))
                self.assertEqual(ready["status"], "ok")
                self.assertEqual(ready["port"], port)
                status = json.loads(_read(f"http://{host}:{port}/api/status"))
                self.assertEqual(status["graph_nodes"], 1)
                graph = json.loads(_read(f"http://{host}:{port}/api/graph"))
                self.assertEqual(graph["nodes"][0]["name"], "Alice")
                personas = json.loads(_read(f"http://{host}:{port}/api/personas"))
                self.assertEqual(personas["personas"], ["Alice"])
                persona = json.loads(_read(f"http://{host}:{port}/api/persona?name=Alice"))
                self.assertEqual(persona["person"], "Alice")
                persona_page = _read(f"http://{host}:{port}/persona?name=Alice")
                self.assertIn("Decision Style", persona_page)
                graph_preview = _read(f"http://{host}:{port}/graph-preview")
                self.assertIn("Graph Preview", graph_preview)
                explanation = json.loads(_read(f"http://{host}:{port}/api/explain?q=Alice"))
                self.assertEqual(explanation["question"], "Alice")
            finally:
                server.shutdown()
                thread.join(timeout=5)
                server.server_close()

    def test_runtime_metadata_can_be_written_to_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            config = _config(root)
            metadata = runtime_metadata(config, "127.0.0.1", 8765)
            path = write_runtime_metadata(root / "run" / "web.json", metadata)
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload["url"], "http://127.0.0.1:8765")
            self.assertEqual(payload["db_dir"], str(config.db_dir))
            self.assertIn("pid", payload)
            remove_runtime_metadata(path)
            self.assertFalse(path.exists())

    def test_search_memory_uses_hybrid_when_embedding_is_available(self) -> None:
        registry.register_embedding("fake-web", FakeWebEmbedder)
        with tempfile.TemporaryDirectory() as temp_dir:
            config = _config(Path(temp_dir), embedding_provider="fake-web")
            FTSStore(config.db_dir / "fulltext.db").add("chunk1", "Alice search memory", {"source_path": "note.md"})
            from myelin.ingest.store import VectorStore

            VectorStore(config.db_dir, use_chroma=False).add("chunk1", "Alice search memory", [19.0, 1.0], {"source_path": "note.md"})
            results = search_memory(config, "Alice", top_k=1)
            self.assertEqual(results[0]["id"], "chunk1")
            self.assertIn(results[0]["channel"], {"vector", "fulltext"})

    def test_search_memory_falls_back_to_fulltext_when_embedding_fails(self) -> None:
        registry.register_embedding("broken-web", BrokenWebEmbedder)
        with tempfile.TemporaryDirectory() as temp_dir:
            config = _config(Path(temp_dir), embedding_provider="broken-web")
            FTSStore(config.db_dir / "fulltext.db").add("chunk1", "Alice fallback memory", {"source_path": "note.md"})
            results = search_memory(config, "Alice", top_k=1)
            self.assertEqual(results[0]["id"], "chunk1")
            self.assertEqual(results[0]["channel"], "fulltext")

    def test_build_explanation_returns_traceable_steps(self) -> None:
        registry.register_embedding("fake-web", FakeWebEmbedder)
        with tempfile.TemporaryDirectory() as temp_dir:
            config = _config(Path(temp_dir), embedding_provider="fake-web")
            FTSStore(config.db_dir / "fulltext.db").add("chunk1", "Alice fixed search latency", {"source_path": "note.md"})
            VectorStore(config.db_dir, use_chroma=False).add("chunk1", "Alice fixed search latency", [19.0, 1.0], {"source_path": "note.md"})
            results = search_memory_results(config, "Alice", top_k=1)
            explanation = build_explanation(config, "Alice", results)
            self.assertIsNotNone(explanation)
            self.assertEqual(explanation["question"], "Alice")
            self.assertGreaterEqual(len(explanation["steps"]), 1)

    def test_web_consolidation_action_returns_notice(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data_dir = root / "data"
            data_dir.mkdir(parents=True, exist_ok=True)
            (data_dir / "notes.md").write_text("Alice reviewed the search rollout on 2026-06-07.", encoding="utf-8")
            config = _config(root)
            server = serve(config, port=_free_port())
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                host, port = server.server_address
                payload = urlencode({"q": "Alice", "explain": "1"}).encode("utf-8")
                request = Request(
                    f"http://{host}:{port}/actions/consolidate",
                    data=payload,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                    method="POST",
                )
                html = _read_request(request)
                self.assertIn("Consolidation complete", html)
            finally:
                server.shutdown()
                thread.join(timeout=5)
                server.server_close()


def _config(root: Path, embedding_provider: str = "ollama") -> Config:
    config_path = root / "config.toml"
    data_dir = str(root / "data").replace("\\", "/")
    db_dir = str(root / "db").replace("\\", "/")
    config_path.write_text(
        f'data_dir = "{data_dir}"\ndb_dir = "{db_dir}"\n[embedding]\nprovider = "{embedding_provider}"\n',
        encoding="utf-8",
    )
    return Config(config_path)


def _profile(person: str) -> PersonalityProfile:
    return PersonalityProfile(
        person,
        DecisionStyle(0.5, 0.6, 0.7, 0.8),
        CommPattern(0.5, 0.6, 0.7),
        (),
    )


def _read(url: str) -> str:
    with urlopen(url, timeout=10) as response:
        return response.read().decode("utf-8")


def _read_request(request: Request) -> str:
    with urlopen(request, timeout=10) as response:
        return response.read().decode("utf-8")


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


if __name__ == "__main__":
    unittest.main()
