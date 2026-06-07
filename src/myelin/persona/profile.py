from __future__ import annotations

from dataclasses import dataclass
import re

from myelin.json_utils import loads_json_object
from myelin.providers.base import ChatMessage, LLMProvider


@dataclass(frozen=True)
class DecisionStyle:
    risk_preference: float
    data_drivenness: float
    speed: float
    collaboration: float


@dataclass(frozen=True)
class CommPattern:
    directness: float
    technical_depth: float
    assertiveness: float


@dataclass(frozen=True)
class PersonalityProfile:
    person: str
    decision_style: DecisionStyle
    communication: CommPattern
    cognitive_biases: tuple[str, ...]


class PersonalityProfileBuilder:
    def __init__(self, llm_provider: LLMProvider | None = None) -> None:
        self.llm_provider = llm_provider

    def build(self, person: str, texts: list[str]) -> PersonalityProfile:
        corpus = "\n".join(texts)
        return _rule_profile(person, corpus)

    async def build_async(self, person: str, texts: list[str]) -> PersonalityProfile:
        corpus = "\n".join(texts)
        fallback = _rule_profile(person, corpus)
        if self.llm_provider is None:
            return fallback
        prompt = (
            "Build a personality profile from evidence. Return strict JSON only with keys: "
            "decision_style, communication, cognitive_biases. Scores must be 0..1. "
            'Example: {"decision_style":{"risk_preference":0.5,"data_drivenness":0.8,'
            '"speed":0.6,"collaboration":0.7},"communication":{"directness":0.6,'
            '"technical_depth":0.8,"assertiveness":0.5},"cognitive_biases":["all_or_nothing"]}\n\n'
            f"Person: {person}\nEvidence:\n{corpus}"
        )
        try:
            response = await self.llm_provider.chat(
                [
                    ChatMessage(role="system", content="You infer personality profiles from evidence."),
                    ChatMessage(role="user", content=prompt),
                ]
            )
            return _profile_from_llm_json(person, response, fallback)
        except Exception:
            return fallback


def _rule_profile(person: str, corpus: str) -> PersonalityProfile:
    return PersonalityProfile(
        person=person,
        decision_style=DecisionStyle(
            risk_preference=_score(corpus, ("risk", "experiment", "试点", "冒险"), ("safe", "保守", "风险控制")),
            data_drivenness=_score(corpus, ("data", "metric", "evidence", "数据", "证据"), ("intuition", "感觉")),
            speed=_score(corpus, ("quick", "today", "immediately", "快速", "马上"), ("wait", "延后", "谨慎")),
            collaboration=_score(corpus, ("together", "review", "team", "协作", "讨论"), ("alone", "独立")),
        ),
        communication=CommPattern(
            directness=_score(corpus, ("must", "need", "直接", "必须"), ("maybe", "perhaps", "可能")),
            technical_depth=_score(corpus, ("architecture", "latency", "embedding", "schema", "架构", "索引"), ("overview", "大概")),
            assertiveness=_score(corpus, ("decide", "recommend", "结论", "建议"), ("unsure", "不确定")),
        ),
        cognitive_biases=tuple(_biases(corpus)),
    )


def _profile_from_llm_json(person: str, response: str, fallback: PersonalityProfile) -> PersonalityProfile:
    data = loads_json_object(response)
    decision = data.get("decision_style", {})
    communication = data.get("communication", {})
    biases = data.get("cognitive_biases", fallback.cognitive_biases)
    if not isinstance(decision, dict) or not isinstance(communication, dict):
        return fallback
    return PersonalityProfile(
        person=person,
        decision_style=DecisionStyle(
            risk_preference=_num(decision, "risk_preference", fallback.decision_style.risk_preference),
            data_drivenness=_num(decision, "data_drivenness", fallback.decision_style.data_drivenness),
            speed=_num(decision, "speed", fallback.decision_style.speed),
            collaboration=_num(decision, "collaboration", fallback.decision_style.collaboration),
        ),
        communication=CommPattern(
            directness=_num(communication, "directness", fallback.communication.directness),
            technical_depth=_num(communication, "technical_depth", fallback.communication.technical_depth),
            assertiveness=_num(communication, "assertiveness", fallback.communication.assertiveness),
        ),
        cognitive_biases=tuple(str(item) for item in biases) if isinstance(biases, list) else fallback.cognitive_biases,
    )


def _num(data: dict[str, object], key: str, default: float) -> float:
    try:
        return max(0.0, min(1.0, float(data.get(key, default))))
    except (TypeError, ValueError):
        return default


def _score(text: str, positive: tuple[str, ...], negative: tuple[str, ...]) -> float:
    lower = text.lower()
    pos = sum(len(re.findall(re.escape(term.lower()), lower)) for term in positive)
    neg = sum(len(re.findall(re.escape(term.lower()), lower)) for term in negative)
    raw = 0.5 + min(0.4, pos * 0.1) - min(0.4, neg * 0.1)
    return max(0.0, min(1.0, raw))


def _biases(text: str) -> list[str]:
    lower = text.lower()
    result: list[str] = []
    if re.search(r"\b(always|never|必须|绝不)\b", lower):
        result.append("all_or_nothing")
    if re.search(r"\b(because we already|投入了|已经花了)\b", lower):
        result.append("sunk_cost")
    if re.search(r"\b(confirm|证明我|支持我的)\b", lower):
        result.append("confirmation_bias")
    return result
