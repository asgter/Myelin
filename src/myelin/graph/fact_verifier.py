from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from myelin.graph.models import FactCheckRecord, FactStatus


@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    claim: str
    supports: bool = True
    source_authority: float = 0.5
    timestamp: datetime | None = None


class FactVerificationEngine:
    stale_days = 365

    def verify(self, claim: str, evidence: list[Evidence]) -> FactCheckRecord:
        supporting = [item for item in evidence if item.supports and _same_claim(claim, item.claim)]
        contradicting = [item for item in evidence if not item.supports and _same_claim(claim, item.claim)]
        confidence = self._score(supporting, contradicting)

        if contradicting and len(contradicting) >= len(supporting):
            status = FactStatus.CONTRADICTED
        elif len(supporting) >= 2 and confidence >= 0.7:
            status = FactStatus.VERIFIED
        elif supporting:
            status = FactStatus.PLAUSIBLE
        else:
            status = FactStatus.STALE

        if status is not FactStatus.CONTRADICTED and supporting and all(_is_stale(item.timestamp) for item in supporting):
            status = FactStatus.STALE

        return FactCheckRecord(
            claim=claim,
            status=status,
            evidence_ids=tuple(item.evidence_id for item in supporting + contradicting),
            confidence=confidence,
            checked_at=datetime.now(timezone.utc),
        )

    def _score(self, supporting: list[Evidence], contradicting: list[Evidence]) -> float:
        if not supporting and not contradicting:
            return 0.0
        support_weight = sum(max(0.0, min(1.0, item.source_authority)) * _recency_weight(item.timestamp) for item in supporting)
        contradiction_weight = sum(
            max(0.0, min(1.0, item.source_authority)) * _recency_weight(item.timestamp) for item in contradicting
        )
        evidence_bonus = min(0.2, len(supporting) * 0.05)
        raw = (support_weight - contradiction_weight) / max(1.0, support_weight + contradiction_weight)
        return max(0.0, min(1.0, 0.5 + raw / 2 + evidence_bonus))


def _same_claim(left: str, right: str) -> bool:
    return " ".join(left.lower().split()) == " ".join(right.lower().split())


def _recency_weight(timestamp: datetime | None) -> float:
    if timestamp is None:
        return 0.8
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    age_days = (datetime.now(timestamp.tzinfo) - timestamp).days
    return max(0.2, 1.0 - age_days / 730)


def _is_stale(timestamp: datetime | None) -> bool:
    if timestamp is None:
        return False
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    age_days = (datetime.now(timestamp.tzinfo) - timestamp).days
    return age_days > FactVerificationEngine.stale_days
