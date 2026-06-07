from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json

from myelin.graph.models import FactCheckRecord, FactStatus
from myelin.json_utils import loads_json_object
from myelin.providers.base import ChatMessage, LLMProvider


@dataclass(frozen=True)
class ContradictionResolution:
    claim: str
    winner_status: FactStatus
    winner_evidence_ids: tuple[str, ...]
    history: tuple[FactCheckRecord, ...]
    reason: str


@dataclass(frozen=True)
class HiddenInsight:
    content: str
    source_claims: tuple[str, ...]
    confidence: float


class InsightEngine:
    def __init__(self, llm_provider: LLMProvider | None = None) -> None:
        self.llm_provider = llm_provider

    def resolve_contradictions(self, records: list[FactCheckRecord]) -> list[ContradictionResolution]:
        grouped: dict[str, list[FactCheckRecord]] = {}
        for record in records:
            grouped.setdefault(_norm(record.claim), []).append(record)

        resolutions: list[ContradictionResolution] = []
        for claim, items in grouped.items():
            if not any(item.status is FactStatus.CONTRADICTED for item in items):
                continue
            winner = max(items, key=lambda item: (_checked_at(item), item.confidence))
            resolutions.append(
                ContradictionResolution(
                    claim=claim,
                    winner_status=winner.status,
                    winner_evidence_ids=winner.evidence_ids,
                    history=tuple(items),
                    reason="newer record wins; confidence used as tie breaker",
                )
            )
        return resolutions

    def discover_hidden_insights(self, records: list[FactCheckRecord]) -> list[HiddenInsight]:
        verified = [record for record in records if record.status in {FactStatus.VERIFIED, FactStatus.PLAUSIBLE}]
        insights: list[HiddenInsight] = []
        claim_text = " ".join(record.claim.lower() for record in verified)
        if "delay" in claim_text and "dependency" in claim_text:
            insights.append(
                HiddenInsight(
                    content="Repeated delays appear linked to dependency management.",
                    source_claims=tuple(record.claim for record in verified if "delay" in record.claim.lower() or "dependency" in record.claim.lower()),
                    confidence=0.7,
                )
            )
        if "expert" in claim_text and "review" in claim_text:
            insights.append(
                HiddenInsight(
                    content="Expertise signals are concentrated around review-heavy work.",
                    source_claims=tuple(record.claim for record in verified if "expert" in record.claim.lower() or "review" in record.claim.lower()),
                    confidence=0.65,
                )
            )
        return insights

    async def discover_hidden_insights_async(self, records: list[FactCheckRecord]) -> list[HiddenInsight]:
        fallback = self.discover_hidden_insights(records)
        if self.llm_provider is None or not records:
            return fallback
        prompt_records = [
            {
                "claim": record.claim,
                "status": record.status.value,
                "confidence": record.confidence,
                "evidence_ids": list(record.evidence_ids),
            }
            for record in records
        ]
        prompt = (
            "Discover non-obvious but evidence-backed insights from fact-check records. "
            "Return strict JSON only with key insights. Each item must include content, source_claims, confidence 0..1. "
            'Example: {"insights":[{"content":"Review bottlenecks cluster around schema changes.",'
            '"source_claims":["claim a","claim b"],"confidence":0.8}]}\n\n'
            f"Records:\n{json.dumps(prompt_records, ensure_ascii=False)}"
        )
        try:
            response = await self.llm_provider.chat(
                [
                    ChatMessage(role="system", content="You derive hidden insights from verified local memory facts."),
                    ChatMessage(role="user", content=prompt),
                ]
            )
            llm_insights = _insights_from_json(response)
        except Exception:
            return fallback
        return _dedupe_insights(llm_insights + fallback)


def _checked_at(record: FactCheckRecord) -> datetime:
    return record.checked_at or datetime.min


def _norm(claim: str) -> str:
    return " ".join(claim.lower().split())


def _insights_from_json(response: str) -> list[HiddenInsight]:
    data = loads_json_object(response)
    raw_items = data.get("insights", [])
    if not isinstance(raw_items, list):
        return []
    insights: list[HiddenInsight] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        content = str(item.get("content", "")).strip()
        source_claims = item.get("source_claims", [])
        if not content or not isinstance(source_claims, list):
            continue
        insights.append(
            HiddenInsight(
                content=content,
                source_claims=tuple(str(claim) for claim in source_claims if str(claim).strip()),
                confidence=_clamp_float(item.get("confidence", 0.7), 0.7),
            )
        )
    return insights


def _dedupe_insights(items: list[HiddenInsight]) -> list[HiddenInsight]:
    seen: set[str] = set()
    result: list[HiddenInsight] = []
    for item in items:
        key = item.content.lower()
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
