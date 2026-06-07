from __future__ import annotations

from myelin.config import Config
from myelin.providers.base import ChatMessage, Embedding, EmbeddingProvider, LLMProvider


class OllamaProvider(LLMProvider, EmbeddingProvider):
    def __init__(self, config: Config | None = None) -> None:
        self.config = config or Config()

    async def chat(self, messages: list[ChatMessage]) -> str:
        import httpx

        payload = {
            "model": self.config.llm_model,
            "messages": [{"role": message.role, "content": message.content} for message in messages],
            "stream": False,
        }
        async with httpx.AsyncClient(base_url=self.config.llm_base_url) as client:
            response = await client.post("/api/chat", json=payload)
            response.raise_for_status()
            data = response.json()
        return str(data.get("message", {}).get("content", ""))

    async def embed(self, text: str) -> Embedding:
        import httpx

        payload = {"model": self.config.embedding_model, "prompt": text}
        async with httpx.AsyncClient(base_url=self.config.embedding_base_url) as client:
            response = await client.post("/api/embeddings", json=payload)
            response.raise_for_status()
            data = response.json()
        return [float(value) for value in data.get("embedding", [])]
