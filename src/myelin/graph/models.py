from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class KGNodeType(str, Enum):
    PERSON = "PERSON"
    CONCEPT = "CONCEPT"
    PROJECT = "PROJECT"
    EVENT = "EVENT"
    DECISION = "DECISION"


class KGEdgeType(str, Enum):
    KNOWS = "KNOWS"
    EXPERT_IN = "EXPERT_IN"
    DECIDED = "DECIDED"
    RELATES_TO = "RELATES_TO"
    CONTRADICTS = "CONTRADICTS"


class FactStatus(str, Enum):
    VERIFIED = "VERIFIED"
    PLAUSIBLE = "PLAUSIBLE"
    CONTRADICTED = "CONTRADICTED"
    STALE = "STALE"


@dataclass(frozen=True)
class KGNode:
    node_id: str
    type: KGNodeType
    name: str
    properties: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class KGEdge:
    source_id: str
    target_id: str
    type: KGEdgeType
    properties: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class TimelineEvent:
    event_id: str
    event_type: str
    timestamp: datetime
    participants: tuple[str, ...] = ()
    version_chain: tuple[str, ...] = ()
    description: str = ""


@dataclass(frozen=True)
class FactCheckRecord:
    claim: str
    status: FactStatus
    evidence_ids: tuple[str, ...] = ()
    confidence: float = 0.0
    checked_at: datetime | None = None
