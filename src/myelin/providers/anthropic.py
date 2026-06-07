from __future__ import annotations

from myelin.config import Config
from myelin.providers.base import ChatMessage, LLMProvider


class AnthropicProvider(LLMProvider):
    """Anthropic Messages-compatible provider for Claude-style endpoints."""

    def __init__(self, config: Config | None = None) -> None:
        self.config = config or Config()

    async def chat(self, messages: list[ChatMessage]) -> str:
        import httpx

        if not self.config.llm_api_key:
            raise RuntimeError("ANTHROPIC_AUTH_TOKEN or MYELIN_LLM_API_KEY is required for anthropic provider.")

        system_parts: list[str] = []
        user_messages: list[dict[str, str]] = []
        for message in messages:
            if message.role == "system":
                system_parts.append(message.content)
                continue
            role = "assistant" if message.role == "assistant" else "user"
            user_messages.append({"role": role, "content": message.content})

        payload: dict[str, object] = {
            "model": self.config.llm_model,
            "max_tokens": 1024,
            "messages": user_messages,
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)

        headers = {
            "x-api-key": self.config.llm_api_key,
            "anthropic-version": "2023-06-01",
        }
        async with httpx.AsyncClient(base_url=self.config.llm_base_url, headers=headers, timeout=60.0) as client:
            response = await client.post("/v1/messages", json=payload)
            response.raise_for_status()
            data = response.json()
        return _extract_text(data)


def _extract_text(data: dict[str, object]) -> str:
    content = data.get("content", "")
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts: list[str] = []
    for item in content:
        if isinstance(item, dict) and isinstance(item.get("text"), str):
            parts.append(str(item["text"]))
    return "\n".join(parts)
