"""Amazon Bedrock chat provider (ADR-005). Model IDs come from configuration only.

Credentials are read by the AWS SDK from the process environment. The bearer token
is never logged, printed, or returned in an error.
"""

from __future__ import annotations

import logging
from typing import Any

from app.core.config import get_settings
from app.services.llm.provider import ProviderError

logger = logging.getLogger(__name__)


class BedrockProvider:
    name = "bedrock"

    def __init__(self, *, model_id: str, region: str | None) -> None:
        if not region:
            raise ProviderError("AWS_REGION is not configured")
        settings = get_settings()
        token = settings.aws_bearer_token_bedrock
        # The SDK reads this variable from the environment. Copy it in without echoing it.
        import os

        if token is not None and "AWS_BEARER_TOKEN_BEDROCK" not in os.environ:
            os.environ["AWS_BEARER_TOKEN_BEDROCK"] = token.get_secret_value()
        self._model_id = model_id
        self._region = region

    def _client(self) -> Any:
        from langchain_aws import ChatBedrockConverse

        return ChatBedrockConverse(
            model=self._model_id,
            region_name=self._region,
            temperature=0,
            max_tokens=4096,
        )

    def complete(self, *, system: str, user: str) -> str:
        from langchain_core.messages import HumanMessage, SystemMessage

        try:
            reply = self._client().invoke(
                [SystemMessage(content=system), HumanMessage(content=user)]
            )
        except Exception as exc:  # provider text may contain request details; do not surface it
            logger.warning("bedrock invocation failed: %s", type(exc).__name__)
            raise ProviderError("model invocation failed") from exc
        content = reply.content
        if isinstance(content, list):
            return "".join(part.get("text", "") for part in content if isinstance(part, dict))
        return str(content)
