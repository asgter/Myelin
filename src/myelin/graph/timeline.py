from __future__ import annotations

from datetime import datetime
import re

from myelin.graph.models import TimelineEvent


class TimelineExtractor:
    def extract(self, text: str) -> list[TimelineEvent]:
        events: list[TimelineEvent] = []
        for index, sentence in enumerate(_sentences(text)):
            timestamp = _extract_timestamp(sentence)
            if timestamp is None:
                continue
            participants = tuple(_extract_participants(sentence))
            event_type = _extract_label(sentence, "type") or "event"
            description = _extract_label(sentence, "what") or sentence
            version_chain = tuple(_extract_supersedes(sentence))
            events.append(
                TimelineEvent(
                    event_id=f"event:{timestamp.date().isoformat()}:{index}",
                    event_type=event_type,
                    timestamp=timestamp,
                    participants=participants,
                    version_chain=version_chain,
                    description=description.strip(),
                )
            )
        return events


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?。！？])\s+|\n+", text) if part.strip()]


def _extract_timestamp(text: str) -> datetime | None:
    match = re.search(r"\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})\b", text)
    if not match:
        return None
    year, month, day = (int(part) for part in match.groups())
    return datetime(year, month, day)


def _extract_participants(text: str) -> list[str]:
    explicit = _extract_label(text, "who")
    if explicit:
        return [part.strip() for part in re.split(r"[,，、]", explicit) if part.strip()]
    return re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}\b", text)


def _extract_supersedes(text: str) -> list[str]:
    match = re.search(r"supersedes[:：]\s*([A-Za-z0-9_:#\-/ ,，]+)", text, re.I)
    if not match:
        return []
    return [part.strip() for part in re.split(r"[,，]", match.group(1)) if part.strip()]


def _extract_label(text: str, label: str) -> str:
    match = re.search(rf"{label}[:：]\s*(.+?)(?=\s+(?:type|who|what|supersedes)[:：]|[.;。；]|$)", text, re.I)
    return match.group(1).strip() if match else ""
