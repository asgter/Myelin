from myelin.providers.base import ChatMessage, EmbeddingProvider, LLMProvider, ProviderRegistry
from myelin.providers.anthropic import AnthropicProvider
from myelin.providers.ollama import OllamaProvider


registry = ProviderRegistry()
registry.register_llm("anthropic", AnthropicProvider)
registry.register_llm("ollama", OllamaProvider)
registry.register_embedding("ollama", OllamaProvider)

__all__ = [
    "AnthropicProvider",
    "ChatMessage",
    "EmbeddingProvider",
    "LLMProvider",
    "OllamaProvider",
    "ProviderRegistry",
    "registry",
]
