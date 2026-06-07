from __future__ import annotations

from dataclasses import dataclass
import re

from myelin.json_utils import loads_json_object
from myelin.providers.base import ChatMessage, LLMProvider


@dataclass(frozen=True)
class SkillEvidence:
    person: str
    skill: str
    evidence_text: str
    source_id: str
    quality: float


@dataclass(frozen=True)
class SkillProfile:
    person: str
    skill: str
    evidence_ids: tuple[str, ...]
    confidence: float


class SkillEvidenceExtractor:
    patterns = (
        re.compile(r"(?P<person>[A-Z][a-z]+|[\u4e00-\u9fff]{2,4}).{0,20}(?:solved|resolved|fixed|解答|解决).{0,20}(?P<skill>[A-Za-z0-9_\-\u4e00-\u9fff ]{2,40})", re.I),
        re.compile(r"(?P<person>[A-Z][a-z]+|[\u4e00-\u9fff]{2,4}).{0,20}(?:proposed|designed|提出|设计).{0,20}(?P<skill>[A-Za-z0-9_\-\u4e00-\u9fff ]{2,40})", re.I),
        re.compile(r"(?P<person>[A-Z][a-z]+|[\u4e00-\u9fff]{2,4}).{0,20}(?:expert in|擅长|熟悉).{0,20}(?P<skill>[A-Za-z0-9_\-\u4e00-\u9fff ]{2,40})", re.I),
    )

    def __init__(self, llm_provider: LLMProvider | None = None) -> None:
        self.llm_provider = llm_provider

    def extract(self, text: str, source_id: str) -> list[SkillEvidence]:
        evidence: list[SkillEvidence] = []
        for sentence in _sentences(text):
            for pattern in self.patterns:
                match = pattern.search(sentence)
                if not match:
                    continue
                evidence.append(
                    SkillEvidence(
                        person=match.group("person").strip(),
                        skill=_clean_skill(match.group("skill")),
                        evidence_text=sentence,
                        source_id=source_id,
                        quality=_quality(sentence),
                    )
                )
        return evidence

    async def extract_async(self, text: str, source_id: str) -> list[SkillEvidence]:
        fallback = self.extract(text, source_id)
        if self.llm_provider is None:
            return fallback
        prompt = (
            "Extract demonstrated skills from the evidence. Return strict JSON only with key evidence. "
            "Each item must include person, skill, evidence_text, quality from 0..1. "
            'Example: {"evidence":[{"person":"Alice","skill":"vector search debugging",'
            '"evidence_text":"Alice fixed vector search latency.","quality":0.9}]}\n\n'
            f"Evidence:\n{text}"
        )
        try:
            response = await self.llm_provider.chat(
                [
                    ChatMessage(role="system", content="You distill skill evidence from work notes."),
                    ChatMessage(role="user", content=prompt),
                ]
            )
            llm_evidence = _skill_evidence_from_json(response, source_id)
        except Exception:
            return fallback
        return _dedupe_evidence(llm_evidence + fallback)


class SkillAggregator:
    def aggregate(self, evidence: list[SkillEvidence]) -> list[SkillProfile]:
        grouped: dict[tuple[str, str], list[SkillEvidence]] = {}
        for item in evidence:
            grouped.setdefault((item.person, item.skill.lower()), []).append(item)
        profiles: list[SkillProfile] = []
        for (person, _), items in grouped.items():
            confidence = _confidence(items)
            profiles.append(
                SkillProfile(
                    person=person,
                    skill=items[0].skill,
                    evidence_ids=tuple(item.source_id for item in items),
                    confidence=confidence,
                )
            )
        return sorted(profiles, key=lambda item: item.confidence, reverse=True)


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?。！？])\s+|\n+", text) if part.strip()]


def _clean_skill(skill: str) -> str:
    return re.sub(r"\s+", " ", skill).strip(" .,;。；")


def _quality(sentence: str) -> float:
    score = 0.5
    if re.search(r"\b(production|accepted|adopted|上线|采纳|落地)\b", sentence, re.I):
        score += 0.3
    if re.search(r"\b(debug|root cause|方案|architecture|架构)\b", sentence, re.I):
        score += 0.2
    return min(1.0, score)


def _confidence(items: list[SkillEvidence]) -> float:
    evidence_score = min(0.5, len(items) * 0.15)
    quality_score = sum(item.quality for item in items) / max(1, len(items)) * 0.5
    return min(1.0, evidence_score + quality_score)


def _skill_evidence_from_json(response: str, source_id: str) -> list[SkillEvidence]:
    data = loads_json_object(response)
    raw_items = data.get("evidence", [])
    if not isinstance(raw_items, list):
        return []
    evidence: list[SkillEvidence] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        person = str(item.get("person", "")).strip()
        skill = str(item.get("skill", "")).strip()
        evidence_text = str(item.get("evidence_text", "")).strip()
        if not person or not skill or not evidence_text:
            continue
        evidence.append(
            SkillEvidence(
                person=person,
                skill=_clean_skill(skill),
                evidence_text=evidence_text,
                source_id=source_id,
                quality=_clamp_float(item.get("quality", 0.7), 0.7),
            )
        )
    return evidence


def _dedupe_evidence(items: list[SkillEvidence]) -> list[SkillEvidence]:
    seen: set[tuple[str, str, str]] = set()
    result: list[SkillEvidence] = []
    for item in items:
        key = (item.person.lower(), item.skill.lower(), item.evidence_text.lower())
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def _clamp_float(value: object, default: float) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return default
