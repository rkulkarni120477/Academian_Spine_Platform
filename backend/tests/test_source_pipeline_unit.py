"""Unit tests for deterministic source preparation. No database, no network."""

from __future__ import annotations

from app.services.sources.pipeline import (
    focus_from_fields,
    focus_words,
    prefer_blueprint,
    source_text_sha256,
    strip_navigation,
)


def test_focus_from_fields_keeps_only_named_fields_in_order() -> None:
    focus = focus_from_fields(
        {"cluster": "Information Technology", "pathway": "Cybersecurity", "sub_cluster": ""}
    )
    assert focus == "Cluster: Information Technology\nPathway: Cybersecurity"


def test_focus_words_use_pathway_fields_and_skip_stopwords() -> None:
    words = focus_words("Cluster: Information Technology\nPathway: Cybersecurity Systems")
    assert words == {"cybersecurity"}


def test_prefer_blueprint_ranks_pathway_hits_then_blueprints_and_caps() -> None:
    links = [
        ("General standards", "https://x.example.org/a"),
        ("Cybersecurity blueprint", "https://x.example.org/b"),
        ("Cybersecurity standards", "https://x.example.org/c"),
    ]
    ranked = prefer_blueprint(links, "Pathway: Cybersecurity", limit=2)
    assert [url for _, url in ranked] == [
        "https://x.example.org/b",
        "https://x.example.org/c",
    ]


def test_strip_navigation_drops_link_only_lines_and_images() -> None:
    raw = "[Home](/)\n![logo](/logo.png) Overview text\n\n\n\nSkip to main content\n[More](/m)"
    assert strip_navigation(raw) == "Overview text"


def test_source_text_sha256_is_stable_hex() -> None:
    digest = source_text_sha256("abc")
    assert digest == source_text_sha256("abc")
    assert len(digest) == 64
