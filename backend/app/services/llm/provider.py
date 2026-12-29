"""Provider interface and selection.

Agents depend only on ``ChatProvider``. Selection is explicit per agent purpose so that
the Ollama provider can never reach a generation, review, or other agent that writes
business data (ADR-009).
"""

from __future__ import annotations

from typing import Final, Protocol

from app.core.config import Settings


class ProviderError(RuntimeError):
    """Raised with a sanitized message. Provider exception text is never returned to users."""


class ChatProvider(Protocol):
    name: str

    def complete(self, *, system: str, user: str) -> str: ...


# Purposes that may use the optional non-Bedrock provider. Only the admin input generator.
OLLAMA_PURPOSES: Final[frozenset[str]] = frozenset({"admin_input_generator"})
BEDROCK_PURPOSES: Final[frozenset[str]] = frozenset(
    {"generation", "enrichment", "review_assist", "crosswalk"}
)


def model_id_for(settings: Settings, purpose: str) -> str:
    """Resolve the Bedrock model ID for a purpose. Falls back to the default model ID."""
    if purpose not in BEDROCK_PURPOSES:
        raise ProviderError("no Bedrock model is configured for this purpose")
    candidate = settings.bedrock_generator_model_id if purpose == "generation" else None
    model_id = candidate or settings.bedrock_model_id
    if not model_id:
        raise ProviderError("BEDROCK_MODEL_ID is not configured")
    return model_id


def build_provider(settings: Settings, purpose: str) -> ChatProvider:
    """Return the provider for a purpose. Bedrock by default; Ollama only for the admin input."""
    from app.services.llm.bedrock import BedrockProvider
    from app.services.llm.ollama import OllamaProvider

    if purpose in OLLAMA_PURPOSES:
        if not settings.ollama_base_url or not settings.ollama_model:
            raise ProviderError("the optional Ollama provider is not configured")
        return OllamaProvider(base_url=settings.ollama_base_url, model=settings.ollama_model)
    if purpose not in BEDROCK_PURPOSES:
        raise ProviderError("unknown model purpose")
    return BedrockProvider(model_id=model_id_for(settings, purpose), region=settings.aws_region)
