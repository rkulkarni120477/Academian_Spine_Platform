"""Amazon Bedrock chat provider using the Converse API (boto3, no extra dependency).

Configuration comes from the process environment: ``BEDROCK_MODEL_ID`` and ``AWS_REGION``.
``AWS_BEARER_TOKEN_BEDROCK`` is read by botocore itself and is never copied, logged or
returned. Any failure raises ``ProviderError`` with a fixed message; provider text is dropped.
"""

from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)
MAX_TOKENS = 4096


class ProviderError(RuntimeError):
    """Sanitised: the message is safe to show. Provider exception text is never included."""


class BedrockChatProvider:
    name = "bedrock"

    def __init__(self, *, model_id: str, region: str, client: Any | None = None) -> None:
        self._model_id = model_id.strip()
        self._region = region.strip()
        self._client = client

    def _runtime(self) -> Any:
        if self._client is None:
            import boto3

            self._client = boto3.client("bedrock-runtime", region_name=self._region)
        return self._client

    def complete(self, *, system: str, user: str) -> str:
        try:
            response = self._runtime().converse(
                modelId=self._model_id,
                system=[{"text": system}],
                messages=[{"role": "user", "content": [{"text": user}]}],
                inferenceConfig={"maxTokens": MAX_TOKENS, "temperature": 0},
            )
            parts = response["output"]["message"]["content"]
            text = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
        except Exception as exc:  # noqa: BLE001 - provider text may carry request details
            logger.warning("bedrock invocation failed: %s", type(exc).__name__)
            raise ProviderError("model invocation failed") from exc
        if not text.strip():
            raise ProviderError("model returned no text")
        return text


def provider_from_environment(client: Any | None = None) -> BedrockChatProvider:
    """Build the provider from the environment. Fails closed when either value is missing."""
    model_id = os.environ.get("BEDROCK_MODEL_ID", "").strip()
    region = os.environ.get("AWS_REGION", "").strip()
    if not model_id:
        raise ProviderError("BEDROCK_MODEL_ID is not configured")
    if not region:
        raise ProviderError("AWS_REGION is not configured")
    return BedrockChatProvider(model_id=model_id, region=region, client=client)


__all__ = ["BedrockChatProvider", "ProviderError", "provider_from_environment"]
