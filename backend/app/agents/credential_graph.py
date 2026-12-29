"""Credential graph: credential name + URLs -> validated pages -> objective items.

Hard rules enforced here:

- Every URL, typed or model-suggested, passes the shared public-address check before any fetch.
  Redirect hops are checked inside ``fetch_text``. Nothing here fetches a private address.
- The model may suggest URLs only. It cannot write objectives. Objectives come from the page
  text through the deterministic parsers, and their printed numbers are copied, not generated.
- The graph returns PROPOSED material only. It has no node that approves or publishes.
- Model calls use the ``enrichment`` purpose, which is Bedrock only.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, Final, TypedDict

from langgraph.graph import END, START, StateGraph

from app.core.url_guard import fetch_text, validate_public_url
from app.services.credentials.parsers import (
    merge_certificate_items,
    numbered_outline_items,
    task_enabler_items,
)
from app.services.llm.provider import ChatProvider

MAX_TYPED_URLS: Final[int] = 4
MAX_DISCOVERED_URLS: Final[int] = 6
MAX_FETCHED_URLS: Final[int] = 8

DISCOVER_SYSTEM: Final[str] = (
    "You list official public web pages that publish the exam objectives or outline for the "
    "named credential. Return ONLY a JSON array of up to 6 https URL strings. Do not invent "
    "URLs. If you are not sure of a URL, leave it out and return [] when nothing is known."
)


class CredentialState(TypedDict, total=False):
    credential_name: str
    typed_urls: list[str]
    discovered_urls: list[str]
    urls: list[str]
    documents: list[dict[str, str]]
    items: list[dict[str, str]]
    problems: list[str]


Check = Callable[[str], str]
Fetch = Callable[[str], str]


def _default_check(url: str) -> str:
    return validate_public_url(url).url


def _default_fetch(url: str) -> str:
    return fetch_text(url)


def build_graph(
    provider: ChatProvider | None,
    *,
    check: Check = _default_check,
    fetch: Fetch = _default_fetch,
) -> Any:
    """Compile the credential graph. ``provider=None`` skips model discovery."""

    def discover(state: CredentialState) -> CredentialState:
        if provider is None:
            return {"discovered_urls": []}
        name = state.get("credential_name", "")
        try:
            reply = provider.complete(system=DISCOVER_SYSTEM, user=f"CREDENTIAL: {name}")
        except Exception:
            return {"discovered_urls": [], "problems": ["URL discovery was unavailable"]}
        return {"discovered_urls": _parse_url_list(reply)[:MAX_DISCOVERED_URLS]}

    def check_urls(state: CredentialState) -> CredentialState:
        candidates = list(state.get("typed_urls", [])[:MAX_TYPED_URLS])
        candidates += state.get("discovered_urls", [])
        problems = list(state.get("problems", []))
        accepted: list[str] = []
        for raw in candidates:
            try:
                canonical = check(raw)
            except ValueError:
                problems.append("a URL was refused: it is not a public https address")
                continue
            if canonical not in accepted:
                accepted.append(canonical)
        return {"urls": accepted[:MAX_FETCHED_URLS], "problems": problems}

    def fetch_pages(state: CredentialState) -> CredentialState:
        documents: list[dict[str, str]] = []
        problems = list(state.get("problems", []))
        for url in state.get("urls", []):
            try:
                documents.append({"url": url, "text": fetch(url)})
            except Exception as exc:
                problems.append(f"{url}: could not be read ({type(exc).__name__})")
        return {"documents": documents, "problems": problems}

    def parse(state: CredentialState) -> CredentialState:
        raw: list[dict[str, str]] = []
        for document in state.get("documents", []):
            raw.extend(numbered_outline_items(document["text"], document["url"]))
            raw.extend(task_enabler_items(document["text"], document["url"]))
        items = merge_certificate_items(raw)
        problems = list(state.get("problems", []))
        if not items:
            problems.append("no objectives were found on the readable pages")
        return {"items": items, "problems": problems}

    builder: StateGraph[CredentialState, None, CredentialState, CredentialState] = StateGraph(
        CredentialState
    )
    builder.add_node("discover", discover)
    builder.add_node("check", check_urls)
    builder.add_node("fetch", fetch_pages)
    builder.add_node("parse", parse)
    builder.add_edge(START, "discover")
    builder.add_edge("discover", "check")
    builder.add_edge("check", "fetch")
    builder.add_edge("fetch", "parse")
    builder.add_edge("parse", END)
    return builder.compile()


def _parse_url_list(reply: str) -> list[str]:
    start, end = reply.find("["), reply.rfind("]")
    if start == -1 or end <= start:
        return []
    try:
        parsed = json.loads(reply[start : end + 1])
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [item.strip() for item in parsed if isinstance(item, str) and item.strip()]


def run_credential_graph(
    credential_name: str,
    typed_urls: list[str],
    *,
    provider: ChatProvider | None = None,
    check: Check = _default_check,
    fetch: Fetch = _default_fetch,
) -> CredentialState:
    """Run the graph once and return items, accepted URLs, and problems."""
    graph = build_graph(provider, check=check, fetch=fetch)
    result: CredentialState = graph.invoke(
        {"credential_name": credential_name, "typed_urls": typed_urls}
    )
    return result
