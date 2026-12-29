"""Credential graph and approval rule, with injected check and fetch. No network or DB."""

from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import pytest

from app.agents.credential_graph import (
    MAX_DISCOVERED_URLS,
    _parse_url_list,
    run_credential_graph,
)
from app.core.url_guard import UnsafeUrlError
from app.services.credentials.models import CredentialProposal
from app.services.credentials.service import assert_may_approve
from app.services.spine.authoring import ForbiddenError

OUTLINE = "1. Fundamentals\n1.1 Identify project objectives for the team\n"


def _check(url: str) -> str:
    if "169.254" in url or "localhost" in url:
        raise UnsafeUrlError("not public")
    return url


class FakeProvider:
    name = "fake"

    def __init__(self, reply: str, fail: bool = False) -> None:
        self.reply = reply
        self.fail = fail

    def complete(self, *, system: str, user: str) -> str:
        if self.fail:
            raise RuntimeError("boom")
        return self.reply


def test_typed_page_is_fetched_and_parsed() -> None:
    state = run_credential_graph(
        "PMP",
        ["https://example.org/outline"],
        check=_check,
        fetch=lambda url: OUTLINE,
    )
    assert [i["id"] for i in state["items"]] == ["1.1"]
    assert state["problems"] == []


def test_private_typed_url_is_refused_before_fetch() -> None:
    fetched: list[str] = []

    def fetch(url: str) -> str:
        fetched.append(url)
        return OUTLINE

    state = run_credential_graph("PMP", ["http://localhost/admin"], check=_check, fetch=fetch)
    assert fetched == []
    assert any("refused" in p for p in state["problems"])


def test_model_discovered_url_goes_through_the_same_check() -> None:
    fetched: list[str] = []

    def fetch(url: str) -> str:
        fetched.append(url)
        return OUTLINE

    reply = json.dumps(["http://169.254.169.254/latest", "https://example.org/ok"])
    state = run_credential_graph("PMP", [], provider=FakeProvider(reply), check=_check, fetch=fetch)
    assert fetched == ["https://example.org/ok"]
    assert state["items"][0]["id"] == "1.1"


def test_failed_fetch_is_reported_not_raised() -> None:
    def fetch(url: str) -> str:
        raise OSError("connection reset")

    state = run_credential_graph("PMP", ["https://example.org/x"], check=_check, fetch=fetch)
    assert state["items"] == []
    assert any("could not be read" in p for p in state["problems"])


def test_discovery_failure_is_reported_and_graph_continues() -> None:
    state = run_credential_graph(
        "PMP",
        ["https://example.org/outline"],
        provider=FakeProvider("", fail=True),
        check=_check,
        fetch=lambda url: OUTLINE,
    )
    assert any("discovery" in p for p in state["problems"])
    assert [i["id"] for i in state["items"]] == ["1.1"]


def test_discovered_urls_are_capped() -> None:
    many = json.dumps([f"https://example.org/{n}" for n in range(20)])
    assert len(_parse_url_list(many)) == 20
    state = run_credential_graph(
        "PMP", [], provider=FakeProvider(many), check=_check, fetch=lambda url: ""
    )
    assert len(state.get("urls", [])) <= MAX_DISCOVERED_URLS


def test_model_text_that_is_not_a_url_list_yields_nothing() -> None:
    assert _parse_url_list("no list here") == []
    assert _parse_url_list("[1, 2]") == []


def test_issuer_cannot_approve_own_proposal() -> None:
    issuer = uuid.uuid4()
    proposal = SimpleNamespace(proposed_by=issuer)
    with pytest.raises(ForbiddenError):
        assert_may_approve(proposal, issuer)  # type: ignore[arg-type]


def test_other_user_passes_the_issuer_rule() -> None:
    proposal = SimpleNamespace(proposed_by=uuid.uuid4())
    assert_may_approve(proposal, uuid.uuid4())  # type: ignore[arg-type]
    assert CredentialProposal.__tablename__ == "credential_proposals"
