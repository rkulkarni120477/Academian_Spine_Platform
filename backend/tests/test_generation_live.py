"""Opt-in live Bedrock smoke test. Skipped unless ACADEMIAN_LIVE_BEDROCK=1.

It makes one small real model call. Never enabled in CI or the default suite.
"""

from __future__ import annotations

import os

import pytest

from app.core.config import get_settings
from app.services.llm.provider import build_provider

pytestmark = pytest.mark.skipif(
    os.environ.get("ACADEMIAN_LIVE_BEDROCK") != "1",
    reason="set ACADEMIAN_LIVE_BEDROCK=1 to run the live Bedrock smoke test",
)


def test_live_bedrock_returns_text() -> None:
    provider = build_provider(get_settings(), "generation")
    reply = provider.complete(system="Reply with one word.", user="Say OK.")
    assert reply.strip()
