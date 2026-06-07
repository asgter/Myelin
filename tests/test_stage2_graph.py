from __future__ import annotations

from datetime import datetime
from pathlib import Path
import tempfile
import unittest

from myelin.graph.fact_verifier import Evidence, FactVerificationEngine
from myelin.graph.models import FactStatus, KGEdge, KGEdgeType, KGNode, KGNodeType
from myelin.graph.ner import NERPipeline
from myelin.graph.ner import LLMEntityRefiner
from myelin.graph.store import GraphStore
from myelin.graph.timeline import TimelineExtractor
from myelin.search import HybridSearchEngine
from myelin.ingest.fts_store import FTSStore
from myelin.ingest.store import VectorStore
from myelin.providers.base import ChatMessage, LLMProvider


class FakeNERLLM(LLMProvider):
    async def chat(self, messages: list[ChatMessage]) -> str:
        return '{"entities":[{"text":"Myelin","type":"PROJECT","confidence":0.95}]}'


class Stage2Tests(unittest.TestCase):
    def test_graph_models_and_store_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "graph.db"
            store = GraphStore(db_path)
            store.add_node(KGNode("p1", KGNodeType.PERSON, "Alice"))
            store.add_node(KGNode("c1", KGNodeType.CONCEPT, "Vector Search"))
            store.add_edge(KGEdge("p1", "c1", KGEdgeType.EXPERT_IN))
            self.assertEqual(store.bfs_traverse("p1"), ["p1", "c1"])
            self.assertEqual(GraphStore(db_path).bfs_traverse("c1"), ["c1", "p1"])

    def test_ner_extracts_entities_and_expert_relation(self) -> None:
        text = "person: Alice concept: Vector Search Alice is expert in retrieval."
        result = __import__("asyncio").run(NERPipeline().extract(text))
        self.assertTrue(any(node.type is KGNodeType.PERSON for node in result.nodes))
        self.assertTrue(any(edge.type is KGEdgeType.EXPERT_IN for edge in result.edges))

    def test_ner_llm_refiner_adds_json_entities(self) -> None:
        text = "Alice discussed retrieval."
        result = __import__("asyncio").run(NERPipeline(LLMEntityRefiner(FakeNERLLM())).extract(text))
        self.assertTrue(any(node.type is KGNodeType.PROJECT and node.name == "Myelin" for node in result.nodes))

    def test_timeline_extractor_reads_timestamp_participants_and_versions(self) -> None:
        events = TimelineExtractor().extract(
            "2026-06-07 type:decision who:Alice,Bob what:Use vector search supersedes:event:old."
        )
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].timestamp, datetime(2026, 6, 7))
        self.assertEqual(events[0].participants, ("Alice", "Bob"))
        self.assertEqual(events[0].version_chain, ("event:old",))

    def test_fact_verifier_marks_verified_and_contradicted(self) -> None:
        engine = FactVerificationEngine()
        verified = engine.verify(
            "A is true",
            [Evidence("e1", "A is true", True, 0.9), Evidence("e2", "A is true", True, 0.9)],
        )
        self.assertIs(verified.status, FactStatus.VERIFIED)
        contradicted = engine.verify(
            "A is true",
            [Evidence("e1", "A is true", True, 0.4), Evidence("e3", "A is true", False, 0.9)],
        )
        self.assertIs(contradicted.status, FactStatus.CONTRADICTED)

    def test_hybrid_search_fuses_vector_and_fulltext_results(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            vector_store = VectorStore(root / "db", use_chroma=False)
            fts_store = FTSStore(root / "db" / "fulltext.db")
            metadata = {"source_path": "note.md", "chunk_index": "0"}
            vector_store.add("a", "alpha memory", [1.0, 0.0], metadata)
            fts_store.add("a", "alpha memory", metadata)
            results = HybridSearchEngine(vector_store, fts_store).search("alpha", [1.0, 0.0], top_k=1)
            self.assertEqual(results[0].result_id, "a")

    def test_hybrid_search_graph_results_are_readable(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            vector_store = VectorStore(root / "db", use_chroma=False)
            fts_store = FTSStore(root / "db" / "fulltext.db")
            graph_store = GraphStore(root / "graph.db")
            graph_store.add_node(KGNode("p1", KGNodeType.PERSON, "Alice", {"role": "architect"}))
            graph_store.add_node(KGNode("c1", KGNodeType.CONCEPT, "Vector Search"))
            graph_store.add_edge(KGEdge("p1", "c1", KGEdgeType.EXPERT_IN))
            results = HybridSearchEngine(vector_store, fts_store, graph_store).search("ignored", [0.0], graph_start_id="p1", top_k=2)
            graph_texts = [result.text for result in results if result.source == "graph"]
            self.assertTrue(any("Alice (PERSON)" in text for text in graph_texts))
            self.assertFalse(any(text == "p1" for text in graph_texts))


if __name__ == "__main__":
    unittest.main()
