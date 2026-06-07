from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Protocol

from myelin.json_utils import loads_json_object
from myelin.graph.models import KGEdge, KGEdgeType, KGNode, KGNodeType
from myelin.providers.base import ChatMessage, LLMProvider


class LLMRefiner(Protocol):
    async def refine_entities(self, text: str, entities: list["EntityCandidate"]) -> list["EntityCandidate"]:
        ...


@dataclass(frozen=True)
class EntityCandidate:
    text: str
    type: KGNodeType
    confidence: float


@dataclass(frozen=True)
class NERResult:
    nodes: tuple[KGNode, ...]
    edges: tuple[KGEdge, ...]


class NERPipeline:
    def __init__(self, llm_refiner: LLMRefiner | None = None) -> None:
        self.llm_refiner = llm_refiner

    async def extract(self, text: str) -> NERResult:
        candidates = self._rule_extract(text)
        if self.llm_refiner is not None:
            candidates = await self.llm_refiner.refine_entities(text, candidates)
        nodes = tuple(_node_from_candidate(candidate) for candidate in _dedupe(candidates))
        edges = tuple(self._extract_relations(text, nodes))
        return NERResult(nodes=nodes, edges=edges)

    def _rule_extract(self, text: str) -> list[EntityCandidate]:
        candidates: list[EntityCandidate] = []
        for match in re.finditer(r"(?:person|人物|负责人)[:：]\s*([A-Za-z][A-Za-z0-9_ -]{1,40}|[\u4e00-\u9fff]{2,4})", text, re.I):
            candidates.append(EntityCandidate(match.group(1).strip(), KGNodeType.PERSON, 0.85))
        for match in re.finditer(r"(?:project|项目)[:：]\s*([A-Za-z0-9_\-\u4e00-\u9fff ]{2,60})", text, re.I):
            candidates.append(EntityCandidate(match.group(1).strip(), KGNodeType.PROJECT, 0.85))
        for match in re.finditer(r"(?:concept|概念|技术)[:：]\s*([A-Za-z0-9_\-\u4e00-\u9fff ]{2,60})", text, re.I):
            candidates.append(EntityCandidate(match.group(1).strip(), KGNodeType.CONCEPT, 0.8))
        for match in re.finditer(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}\b", text):
            candidates.append(EntityCandidate(match.group(0), KGNodeType.PERSON, 0.55))
        return candidates

    def _extract_relations(self, text: str, nodes: tuple[KGNode, ...]) -> list[KGEdge]:
        people = [node for node in nodes if node.type is KGNodeType.PERSON]
        concepts = [node for node in nodes if node.type is KGNodeType.CONCEPT]
        edges: list[KGEdge] = []
        if re.search(r"\b(expert|skilled|擅长|专家|熟悉)\b", text, re.I):
            for person in people:
                for concept in concepts:
                    edges.append(KGEdge(person.node_id, concept.node_id, KGEdgeType.EXPERT_IN, {"source": "rule"}))
        if re.search(r"\b(knows|了解|认识)\b", text, re.I):
            for person in people:
                for concept in concepts:
                    edges.append(KGEdge(person.node_id, concept.node_id, KGEdgeType.KNOWS, {"source": "rule"}))
        return edges


class LLMEntityRefiner:
    def __init__(self, provider: LLMProvider) -> None:
        self.provider = provider

    async def refine_entities(self, text: str, entities: list[EntityCandidate]) -> list[EntityCandidate]:
        prompt = (
            "Extract knowledge graph entities from the text. "
            "Return strict JSON only: "
            '{"entities":[{"text":"Alice","type":"PERSON","confidence":0.9}]} '
            "Allowed types: PERSON, CONCEPT, PROJECT, EVENT, DECISION.\n\n"
            f"Text:\n{text}"
        )
        try:
            response = await self.provider.chat(
                [
                    ChatMessage(role="system", content="You refine NER candidates for a local knowledge graph."),
                    ChatMessage(role="user", content=prompt),
                ]
            )
            refined = _parse_llm_entities(response)
        except Exception:
            return entities
        return entities + refined if refined else entities


def _dedupe(candidates: list[EntityCandidate]) -> list[EntityCandidate]:
    seen: set[tuple[str, KGNodeType]] = set()
    result: list[EntityCandidate] = []
    for candidate in sorted(candidates, key=lambda item: item.confidence, reverse=True):
        key = (candidate.text.lower(), candidate.type)
        if key in seen:
            continue
        seen.add(key)
        result.append(candidate)
    return result


def _node_from_candidate(candidate: EntityCandidate) -> KGNode:
    normalized = re.sub(r"\s+", "_", candidate.text.strip().lower())
    return KGNode(
        node_id=f"{candidate.type.value.lower()}:{normalized}",
        type=candidate.type,
        name=candidate.text,
        properties={"confidence": f"{candidate.confidence:.2f}"},
    )


def _parse_llm_entities(response: str) -> list[EntityCandidate]:
    data = loads_json_object(response)
    raw_entities = data.get("entities", [])
    if not isinstance(raw_entities, list):
        return []
    entities: list[EntityCandidate] = []
    for item in raw_entities:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text", "")).strip()
        type_name = str(item.get("type", "")).upper()
        if not text or type_name not in KGNodeType.__members__:
            continue
        try:
            confidence = float(item.get("confidence", 0.75))
        except (TypeError, ValueError):
            confidence = 0.75
        entities.append(EntityCandidate(text=text, type=KGNodeType[type_name], confidence=max(0.0, min(1.0, confidence))))
    return entities
