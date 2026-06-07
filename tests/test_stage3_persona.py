from __future__ import annotations

from datetime import datetime
from pathlib import Path
import tempfile
import unittest
import asyncio
from unittest.mock import patch

from myelin.graph.models import FactCheckRecord, FactStatus
from myelin.inference import InferenceChainEngine
from myelin.insights import InsightEngine
from myelin.persona.profile import PersonalityProfileBuilder
from myelin.persona.skills import SkillAggregator, SkillEvidenceExtractor
from myelin.persona.store import PersonaStore
from myelin.providers.base import ChatMessage, LLMProvider
from myelin.search import SearchResult


class FakeProfileLLM(LLMProvider):
    async def chat(self, messages: list[ChatMessage]) -> str:
        return (
            '{"decision_style":{"risk_preference":0.2,"data_drivenness":0.95,'
            '"speed":0.7,"collaboration":0.8},'
            '"communication":{"directness":0.6,"technical_depth":0.9,"assertiveness":0.7},'
            '"cognitive_biases":["confirmation_bias"]}'
        )


class BadProfileLLM(LLMProvider):
    async def chat(self, messages: list[ChatMessage]) -> str:
        return "not json"


class FakeSkillLLM(LLMProvider):
    async def chat(self, messages: list[ChatMessage]) -> str:
        return (
            '{"evidence":[{"person":"Bob","skill":"incident command",'
            '"evidence_text":"Bob coordinated the incident response and reduced rollback time.",'
            '"quality":0.92}]}'
        )


class FakeInsightLLM(LLMProvider):
    async def chat(self, messages: list[ChatMessage]) -> str:
        return (
            '{"insights":[{"content":"Dependency delays concentrate around review handoffs.",'
            '"source_claims":["Delay came from dependency issue"],"confidence":0.88}]}'
        )


class FakeInferenceLLM(LLMProvider):
    async def chat(self, messages: list[ChatMessage]) -> str:
        return (
            '{"steps":[{"premise":"because evidence","conclusion":"The evidence directly explains the why question.",'
            '"evidence_chunk_ids":["chunk1"]}],'
            '"final_conclusion":"The answer follows from the cited evidence."}'
        )


class Stage3Tests(unittest.TestCase):
    def test_skill_evidence_extraction_and_aggregation(self) -> None:
        text = "Alice solved vector search debug in production. Alice proposed retrieval architecture adopted by team."
        evidence = SkillEvidenceExtractor().extract(text, "chunk1")
        profiles = SkillAggregator().aggregate(evidence)
        self.assertEqual(len(evidence), 2)
        self.assertEqual(profiles[0].person, "Alice")
        self.assertGreater(profiles[0].confidence, 0.0)

    def test_skill_evidence_extractor_uses_llm_json_when_available(self) -> None:
        evidence = asyncio.run(SkillEvidenceExtractor(FakeSkillLLM()).extract_async("plain evidence", "chunk2"))
        self.assertTrue(any(item.person == "Bob" and item.skill == "incident command" for item in evidence))
        self.assertGreater(evidence[0].quality, 0.9)

    def test_personality_profile_builder_detects_traits_and_bias(self) -> None:
        profile = PersonalityProfileBuilder().build(
            "Alice",
            ["We need data evidence and architecture review. We must decide quickly, never wait."],
        )
        self.assertGreater(profile.decision_style.data_drivenness, 0.5)
        self.assertGreater(profile.communication.technical_depth, 0.5)
        self.assertIn("all_or_nothing", profile.cognitive_biases)

    def test_personality_profile_builder_uses_llm_json_when_available(self) -> None:
        profile = asyncio.run(PersonalityProfileBuilder(FakeProfileLLM()).build_async("Alice", ["plain text"]))
        self.assertEqual(profile.decision_style.data_drivenness, 0.95)
        self.assertEqual(profile.communication.technical_depth, 0.9)
        self.assertEqual(profile.cognitive_biases, ("confirmation_bias",))

    def test_personality_profile_builder_falls_back_on_bad_llm_json(self) -> None:
        profile = asyncio.run(PersonalityProfileBuilder(BadProfileLLM()).build_async("Alice", ["data architecture"]))
        self.assertGreater(profile.decision_style.data_drivenness, 0.5)

    def test_persona_store_saves_lists_and_reads_profile(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = PersonaStore(Path(temp_dir) / "personas.db")
            profile = PersonalityProfileBuilder().build("Alice", ["data review"])
            store.save(profile, "person:alice")
            self.assertEqual(store.list(), ["Alice"])
            self.assertEqual(store.get("Alice")["person"], "Alice")

    def test_insight_engine_resolves_contradictions_and_discovers_insights(self) -> None:
        records = [
            FactCheckRecord("A is true", FactStatus.PLAUSIBLE, ("e1",), 0.4, datetime(2026, 1, 1)),
            FactCheckRecord("A is true", FactStatus.CONTRADICTED, ("e2",), 0.9, datetime(2026, 2, 1)),
            FactCheckRecord("Delay came from dependency issue", FactStatus.VERIFIED, ("e3",), 0.8, datetime(2026, 3, 1)),
        ]
        engine = InsightEngine()
        self.assertEqual(len(engine.resolve_contradictions(records)[0].history), 2)
        self.assertTrue(engine.discover_hidden_insights(records))

    def test_insight_engine_uses_llm_json_when_available(self) -> None:
        records = [
            FactCheckRecord("Delay came from dependency issue", FactStatus.VERIFIED, ("e3",), 0.8, datetime(2026, 3, 1)),
        ]
        insights = asyncio.run(InsightEngine(FakeInsightLLM()).discover_hidden_insights_async(records))
        self.assertTrue(any("review handoffs" in item.content for item in insights))
        self.assertGreater(insights[0].confidence, 0.8)

    def test_inference_chain_tracks_evidence_chunk_ids(self) -> None:
        chain = InferenceChainEngine().build(
            "why?",
            [SearchResult("chunk1", "because evidence", "vector", 1.0, {})],
        )
        self.assertEqual(chain.steps[0].evidence_chunk_ids, ("chunk1",))
        self.assertIn("1 evidence", chain.final_conclusion)

    def test_inference_chain_uses_llm_reasoning_when_available(self) -> None:
        chain = asyncio.run(
            InferenceChainEngine(FakeInferenceLLM()).build_async(
                "why?",
                [SearchResult("chunk1", "because evidence", "vector", 1.0, {})],
            )
        )
        self.assertEqual(chain.steps[0].conclusion, "The evidence directly explains the why question.")
        self.assertEqual(chain.final_conclusion, "The answer follows from the cited evidence.")

    def test_shared_json_loader_is_used_by_llm_modules(self) -> None:
        with patch(
            "myelin.inference.loads_json_object",
            return_value={
                "steps": [{"premise": "because evidence", "conclusion": "done", "evidence_chunk_ids": ["chunk1"]}],
                "final_conclusion": "done",
            },
        ) as inference_loader:
            chain = asyncio.run(
                InferenceChainEngine(FakeInferenceLLM()).build_async(
                    "why?",
                    [SearchResult("chunk1", "because evidence", "vector", 1.0, {})],
                )
            )
        self.assertEqual(chain.final_conclusion, "done")
        self.assertEqual(inference_loader.call_count, 1)


if __name__ == "__main__":
    unittest.main()
