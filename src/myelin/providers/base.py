from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TypeAlias


Embedding: TypeAlias = list[float]


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str


class LLMProvider(ABC):
    @abstractmethod
    async def chat(self, messages: list[ChatMessage]) -> str:
        """Return a model response for the provided conversation."""


class EmbeddingProvider(ABC):
    @abstractmethod
    async def embed(self, text: str) -> Embedding:
        """Return an embedding vector for text."""


class ProviderRegistry:
    def __init__(self) -> None:
        self._llm_providers: dict[str, type[LLMProvider]] = {}
        self._embedding_providers: dict[str, type[EmbeddingProvider]] = {}

    def register_llm(self, name: str, provider: type[LLMProvider]) -> None:
        self._llm_providers[name] = provider

    def register_embedding(self, name: str, provider: type[EmbeddingProvider]) -> None:
        self._embedding_providers[name] = provider

    def get_llm(self, name: str) -> type[LLMProvider]:
        try:
            return self._llm_providers[name]
        except KeyError as error:
            raise KeyError(f"Unknown LLM provider: {name}") from error

    def get_embedding(self, name: str) -> type[EmbeddingProvider]:
        try:
            return self._embedding_providers[name]
        except KeyError as error:
            raise KeyError(f"Unknown embedding provider: {name}") from error
