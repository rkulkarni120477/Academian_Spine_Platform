"""Deterministic source preparation shared by crawling and later generation steps.

Ported from the reference ``app/generation/source_pipeline.py`` helpers that do not call
a model: navigation stripping, focus words, and blueprint-first ranking of linked
documents. Model-driven extraction is not part of this module.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence

# Pathway and sub-cluster words rank linked documents. Cluster words are not used
# because they are too broad to separate one pathway document from another.
FOCUS_FIELDS = ("Sub-cluster", "Pathway")
FOCUS_STOPWORDS = frozenset(
    [
        "and",
        "the",
        "for",
        "with",
        "career",
        "cluster",
        "pathway",
        "pathways",
        "program",
        "programs",
        "services",
        "systems",
        "education",
        "technology",
        "general",
    ]
)
FOCUS_LABELS: tuple[tuple[str, str], ...] = (
    ("Cluster", "cluster"),
    ("Sub-cluster", "sub_cluster"),
    ("Pathway", "pathway"),
    ("Target credentials", "target_credentials"),
    ("Foundation standards", "foundation_standards"),
)

_LINK_ONLY_LINE = re.compile(
    r"^\s*(?:[*+-]|\d+\.)?\s*(?:#{1,6}\s*)?(?:\[[^\]]*\]\([^)]*\)[\s|,.\-]*)+$"
)
_NAV_NOISE_LINE = re.compile(
    r"(?i)^\s*_?(expand this section|close menu|skip to main content)_?\s*$"
)
_MD_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")


def focus_from_fields(fields: Mapping[str, object]) -> str:
    """Pathway description used to rank documents. Empty when the spine names none."""
    lines = []
    for label, key in FOCUS_LABELS:
        value = str(fields.get(key) or "").strip()
        if value:
            lines.append(f"{label}: {value}")
    return "\n".join(lines)


def focus_words(focus: str) -> set[str]:
    words: set[str] = set()
    for line in focus.splitlines():
        label, _, value = line.partition(":")
        if label.strip() in FOCUS_FIELDS:
            words |= {
                word
                for word in re.findall(r"[a-z]{4,}", value.lower())
                if word not in FOCUS_STOPWORDS
            }
    return words


def prefer_blueprint(
    links: Sequence[tuple[str, str]], focus: str = "", *, limit: int
) -> list[tuple[str, str]]:
    """Pathway matches first, then blueprints, capped at ``limit``."""
    words = focus_words(focus)

    def rank(item: tuple[str, str]) -> tuple[int, int]:
        label = item[0].lower()
        hits = sum(1 for word in words if word in label)
        blueprint = 0 if re.search(r"(?i)blueprint", item[0]) else 1
        return (-hits, blueprint)

    return sorted(links, key=rank)[:limit]


def strip_navigation(text: str) -> str:
    """Drop menu lines (lines that are only links), images, and widget labels."""
    kept: list[str] = []
    for line in text.splitlines():
        if _LINK_ONLY_LINE.match(line) or _NAV_NOISE_LINE.match(line):
            continue
        line = _MD_IMAGE.sub("", line)
        if not line.strip() and kept and not kept[-1].strip():
            continue
        kept.append(line)
    return "\n".join(kept).strip()


def source_text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
