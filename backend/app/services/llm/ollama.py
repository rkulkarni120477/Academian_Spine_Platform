"""Optional Ollama provider for the admin input generator only (ADR-009).

Never used by generation, enrichment, review, or crosswalk. Output is not persisted here.
"""

from __future__ import annotations

import logging

from app.services.llm.provider import OLLAMA_PURPOSES, ProviderError

logger = logging.getLogger(__name__)


class OllamaProvider:
    name = "ollama"

    def __init__(
        self, *, base_url: str, model: str, purpose: str = "admin_input_generator"
    ) -> None:
        if purpose not in OLLAMA_PURPOSES:
            raise ProviderError("Ollama is not permitted for this purpose")
        self._base_url = base_url
        self._model = model

    def complete(self, *, system: str, user: str) -> str:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_ollama import ChatOllama

        try:
            client = ChatOllama(model=self._model, base_url=self._base_url, temperature=0)
            reply = client.invoke([SystemMessage(content=system), HumanMessage(content=user)])
        except Exception as exc:
            logger.warning("ollama invocation failed: %s", type(exc).__name__)
            raise ProviderError("model invocation failed") from exc
        return str(reply.content)
