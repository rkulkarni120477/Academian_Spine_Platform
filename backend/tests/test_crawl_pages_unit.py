"""Unit tests for guarded page reading. Fake fetchers only; no network."""

from __future__ import annotations

import pytest

from app.core.url_guard import FetchError, UnsafeUrlError, fetch_text
from app.services.crawl.pages import (
    clean_url,
    is_attachment_url,
    markdown_standard_links,
    read_page,
    sibling_page,
)

PAGE = "https://standards.example.org/pathway/cyber"


def _fake(pages: dict[str, str]):  # type: ignore[no-untyped-def]
    calls: list[str] = []

    def fetch(url: str) -> str:
        calls.append(url)
        if url not in pages:
            raise FetchError("source could not be fetched")
        return pages[url]

    return fetch, calls


def test_read_page_returns_text_and_strips_menu_lines() -> None:
    fetch, _ = _fake({PAGE: "[Home](/home)\n\nCybersecurity pathway overview.\n\n[Contact](/c)"})
    text = read_page(PAGE, fetch=fetch)
    assert "Cybersecurity pathway overview." in text
    assert "[Home]" not in text


def test_read_page_raises_when_guarded_fetch_fails() -> None:
    fetch, _ = _fake({})
    with pytest.raises(FetchError):
        read_page(PAGE, fetch=fetch)


def test_read_page_rejects_empty_body() -> None:
    fetch, _ = _fake({PAGE: "   "})
    with pytest.raises(FetchError):
        read_page(PAGE, fetch=fetch)


def test_linked_standards_document_is_appended_pathway_match_first() -> None:
    blueprint = "https://standards.example.org/docs/networking-blueprint.txt"
    other = "https://standards.example.org/docs/welding-blueprint.txt"
    landing = (
        f"Cybersecurity pathway.\n[Networking blueprint]({blueprint}) "
        f"and [Welding standards]({other})"
    )
    fetch, calls = _fake({PAGE: landing, blueprint: "NET BODY", other: "WELD BODY"})
    focus = "Sub-cluster: Networking\nPathway: Cybersecurity"
    text = read_page(PAGE, fetch=fetch, focus=focus)
    assert "--- Linked document: Networking blueprint ---" in text
    assert "NET BODY" in text
    assert calls.index(blueprint) < calls.index(other)


def test_linked_document_refused_by_guard_is_skipped() -> None:
    private = "https://standards.example.org/docs/standards-private.txt"
    landing = f"Cybersecurity pathway. [Standards doc]({private})"

    def fetch(url: str) -> str:
        if url == private:
            raise UnsafeUrlError("host resolves to a non-public address")
        return landing

    text = read_page(PAGE, fetch=fetch)
    assert "Cybersecurity pathway." in text
    assert "Linked document" not in text


def test_attachment_url_is_not_navigation_stripped() -> None:
    url = "https://standards.example.org/files/blueprint.pdf.aspx"
    assert is_attachment_url(url)
    fetch, _ = _fake({url: "[Menu](/m)\nBody text"})
    assert read_page(url, fetch=fetch) == "[Menu](/m)\nBody text"


def test_default_fetch_refuses_loopback_before_any_request() -> None:
    with pytest.raises(UnsafeUrlError):
        read_page("http://127.0.0.1/admin", fetch=fetch_text)


def test_clean_url_resolves_relative_and_rejects_unusable() -> None:
    assert (
        clean_url("docs/a.pdf", "https://x.example.org/p/") == "https://x.example.org/p/docs/a.pdf"
    )
    assert clean_url("javascript:alert(1)", "https://x.example.org/") == ""
    assert clean_url('bad"quote', "https://x.example.org/") == ""


def test_markdown_standard_links_keep_only_standards_labels() -> None:
    text = "[Blueprint](https://x.example.org/b.pdf) [About us](https://x.example.org/about)"
    assert markdown_standard_links(text, "https://x.example.org/") == [
        ("Blueprint", "https://x.example.org/b.pdf")
    ]


def test_sibling_catalog_page_is_not_treated_as_a_document() -> None:
    assert sibling_page(
        "https://x.example.org/hvac/other", "https://x.example.org/hvac/index", "Related"
    )
    assert not sibling_page(
        "https://x.example.org/files/b.pdf", "https://x.example.org/hvac/index", "Blueprint"
    )
