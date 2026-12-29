"""Provider choice for the admin input generator (ADR-005, ADR-009).

Bedrock is the default. Ollama is used only when both its base URL and model are configured,
and only here. Generation, enrichment, review, and crosswalk never reach this module.
"""

from __future__ import annotations

from app.core.config import Settings
from app.services.input_generator.derive import TextProvider
from app.services.llm.bedrock import BedrockProvider
from app.services.llm.ollama import OllamaProvider
from app.services.llm.provider import ProviderError


def admin_input_provider(settings: Settings) -> TextProvider:
    if settings.ollama_base_url and settings.ollama_model:
        return OllamaProvider(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            purpose="admin_input_generator",
        )
    if not settings.bedrock_model_id:
        raise ProviderError("BEDROCK_MODEL_ID is not configured")
    return BedrockProvider(model_id=settings.bedrock_model_id, region=settings.aws_region)
