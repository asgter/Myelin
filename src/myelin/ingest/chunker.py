from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class TextChunk:
    index: int
    text: str
    token_count: int


class TextChunker:
    def __init__(self, max_tokens: int = 512) -> None:
        if max_tokens <= 0:
            raise ValueError("max_tokens must be positive")
        self.max_tokens = max_tokens

    def chunk(self, text: str) -> list[TextChunk]:
        units = _semantic_units(text)
        chunks: list[TextChunk] = []
        current: list[str] = []
        current_tokens = 0

        for unit in units:
            unit_tokens = _count_tokens(unit)
            if current and current_tokens + unit_tokens > self.max_tokens:
                chunks.append(_make_chunk(len(chunks), current))
                current = []
                current_tokens = 0

            if unit_tokens > self.max_tokens:
                for piece in _split_long_unit(unit, self.max_tokens):
                    if current:
                        chunks.append(_make_chunk(len(chunks), current))
                        current = []
                        current_tokens = 0
                    chunks.append(_make_chunk(len(chunks), [piece]))
                continue

            current.append(unit)
            current_tokens += unit_tokens

        if current:
            chunks.append(_make_chunk(len(chunks), current))
        return chunks


def _semantic_units(text: str) -> list[str]:
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    units: list[str] = []
    for paragraph in paragraphs:
        if _count_tokens(paragraph) <= 512:
            units.append(paragraph)
            continue
        sentences = re.split(r"(?<=[.!?。！？])\s+", paragraph)
        units.extend(sentence.strip() for sentence in sentences if sentence.strip())
    return units


def _split_long_unit(text: str, max_tokens: int) -> list[str]:
    tokens = text.split()
    if len(tokens) > 1:
        return [" ".join(tokens[index : index + max_tokens]) for index in range(0, len(tokens), max_tokens)]
    return [text[index : index + max_tokens] for index in range(0, len(text), max_tokens)]


def _make_chunk(index: int, parts: list[str]) -> TextChunk:
    text = "\n\n".join(part.strip() for part in parts if part.strip())
    return TextChunk(index=index, text=text, token_count=_count_tokens(text))


def _count_tokens(text: str) -> int:
    words = re.findall(r"\w+|[^\w\s]", text, flags=re.UNICODE)
    return max(1, len(words))
