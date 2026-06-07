from __future__ import annotations

from dataclasses import dataclass
import json

from myelin.json_utils import loads_json_object
from myelin.providers.base import ChatMessage, LLMProvider
from myelin.search import SearchResult


@dataclass(frozen=True)
class InferenceStep:
    premise: str
    conclusion: str
    evidence_chunk_ids: tuple[str, ...]


@dataclass(frozen=True)
class InferenceChain:
    question: str
    steps: tuple[InferenceStep, ...]
    final_conclusion: str


class InferenceChainEngine:
    def __init__(self, llm_provider: LLMProvider | None = None) -> None:
        self.llm_provider = llm_provider

    def build(self, question: str, results: list[SearchResult]) -> InferenceChain:
        steps: list[InferenceStep] = []
        for result in results:
            premise = result.text.strip()
            if not premise:
                continue
            conclusion = f"Evidence from {result.source} is relevant to the question."
            steps.append(InferenceStep(premise=premise, conclusion=conclusion, evidence_chunk_ids=(result.result_id,)))
        final = "No evidence available." if not steps else f"{len(steps)} evidence-backed inference steps found."
        return InferenceChain(question=question, steps=tuple(steps), final_conclusion=final)

    async def build_async(self, question: str, results: list[SearchResult]) -> InferenceChain:
        fallback = self.build(question, results)
        if self.llm_provider is None or not results:
            return fallback
        evidence = [
            {
                "id": result.result_id,
                "source": result.source,
                "score": result.score,
                "text": result.text,
            }
            for result in results
        ]
        prompt = (
            "Build a traceable inference chain that answers the question using only the evidence. "
            "Avoid generic relevance statements. Each step must connect a concrete premise to a concrete conclusion. "
            "Return strict JSON only with keys steps and final_conclusion. "
            'Example: {"steps":[{"premise":"Alice fixed vector search latency.",'
            '"conclusion":"Alice has direct experience debugging vector retrieval systems.",'
            '"evidence_chunk_ids":["chunk1"]}],"final_conclusion":"Alice is the best reviewer for vector retrieval issues."}\n\n'
            f"Question: {question}\nEvidence:\n{json.dumps(evidence, ensure_ascii=False)}"
        )
        try:
            response = await self.llm_provider.chat(
                [
                    ChatMessage(role="system", content="You produce evidence-grounded reasoning chains."),
                    ChatMessage(role="user", content=prompt),
                ]
            )
            chain = _chain_from_json(question, response)
        except Exception:
            return fallback
        return chain if chain.steps else fallback


def _chain_from_json(question: str, response: str) -> InferenceChain:
    data = loads_json_object(response)
    raw_steps = data.get("steps", [])
    steps: list[InferenceStep] = []
    if isinstance(raw_steps, list):
        for item in raw_steps:
            if not isinstance(item, dict):
                continue
            premise = str(item.get("premise", "")).strip()
            conclusion = str(item.get("conclusion", "")).strip()
            raw_ids = item.get("evidence_chunk_ids", [])
            if not premise or not conclusion or not isinstance(raw_ids, list):
                continue
            steps.append(
                InferenceStep(
                    premise=premise,
                    conclusion=conclusion,
                    evidence_chunk_ids=tuple(str(chunk_id) for chunk_id in raw_ids if str(chunk_id).strip()),
                )
            )
    final = str(data.get("final_conclusion", "")).strip()
    return InferenceChain(question=question, steps=tuple(steps), final_conclusion=final or "No evidence-grounded conclusion available.")
