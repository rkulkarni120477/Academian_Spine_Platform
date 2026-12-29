"""Provider selection and the Ollama purpose restriction (ADR-009). No network."""

from __future__ import annotations

import pytest

from app.core.config import Settings
from app.services.llm.bedrock import BedrockProvider
from app.services.llm.ollama import OllamaProvider
from app.services.llm.provider import ProviderError, build_provider, model_id_for


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {"app_env": "test", "auth_secret": "x" * 40}
    base.update(overrides)
    return Settings(_env_file=None, **base)  # type: ignore[arg-type]


def test_generation_uses_bedrock_with_configured_model() -> None:
    settings = _settings(aws_region="us-east-1", bedrock_model_id="model-default")
    provider = build_provider(settings, "generation")
    assert isinstance(provider, BedrockProvider)


def test_generator_model_override_wins_for_generation() -> None:
    settings = _settings(bedrock_model_id="default-m", bedrock_generator_model_id="gen-m")
    assert model_id_for(settings, "generation") == "gen-m"
    assert model_id_for(settings, "enrichment") == "default-m"


def test_missing_model_id_fails_closed() -> None:
    with pytest.raises(ProviderError):
        model_id_for(_settings(), "generation")


def test_bedrock_requires_region() -> None:
    settings = _settings(bedrock_model_id="m")
    with pytest.raises(ProviderError):
        build_provider(settings, "generation")


def test_ollama_only_for_admin_input_generator() -> None:
    settings = _settings(
        ollama_base_url="http://localhost:11434",
        ollama_model="llama",
        aws_region="us-east-1",
        bedrock_model_id="m",
    )
    assert isinstance(build_provider(settings, "admin_input_generator"), OllamaProvider)
    for purpose in ("generation", "enrichment", "review_assist", "crosswalk"):
        provider = build_provider(settings, purpose)
        assert isinstance(provider, BedrockProvider)


def test_ollama_unconfigured_fails_closed() -> None:
    with pytest.raises(ProviderError):
        build_provider(_settings(), "admin_input_generator")


def test_ollama_refuses_business_purposes() -> None:
    with pytest.raises(ProviderError):
        OllamaProvider(base_url="http://localhost:11434", model="m", purpose="generation")


def test_unknown_purpose_is_refused() -> None:
    with pytest.raises(ProviderError):
        build_provider(_settings(aws_region="us-east-1", bedrock_model_id="m"), "unknown")
