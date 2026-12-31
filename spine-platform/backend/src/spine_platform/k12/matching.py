"""USMO-to-standard matching for duplicate rows. Pure functions, no model calls."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from spine_platform.k12.constants import SOURCE_REF_CODES, STANDARD_SOURCES

_MATCH_STOP = frozenset(
    [
        "a",
        "an",
        "the",
        "of",
        "and",
        "or",
        "to",
        "for",
        "in",
        "on",
        "with",
        "their",
        "its",
        "by",
        "from",
        "into",
        "over",
        "including",
    ]
)

_STATE_PREFIX_BY_CODE: dict[str, str] = {
    SOURCE_REF_CODES[key]: prefix for key, prefix, _, _ in STANDARD_SOURCES if key != "advance_cte"
}
_STATE_FIELD_SUFFIXES = ("id", "text", "uri", "relationship")


def match_tokens(text: str) -> set[str]:
    return {
        word
        for word in re.findall(r"[a-z0-9]+", text.lower())
        if len(word) > 2 and word not in _MATCH_STOP
    }


def text_similarity(usmo: str, standard: str) -> float:
    """Share of the shorter text's words that appear in both."""
    left, right = match_tokens(usmo), match_tokens(standard)
    if not left or not right:
        return 0.0
    return len(left & right) / min(len(left), len(right))


def filled_standards(row: Mapping[str, Any]) -> list[tuple[str, str, str]]:
    """(prefix, id, text) per state standard and certificate on the row. Advance CTE excluded."""
    slots: list[tuple[str, str, str]] = []
    prefixes = list(dict.fromkeys(_STATE_PREFIX_BY_CODE.values()))
    certs = sorted(
        key[: key.rfind("_")]
        for key in row
        if str(key).startswith("cert__") and str(key).endswith("_id")
    )
    for prefix in [*prefixes, *certs]:
        ident = str(row.get(f"{prefix}_id") or "").strip()
        text = str(row.get(f"{prefix}_text") or "").strip()
        if ident and text:
            slots.append((prefix, ident, text))
    return slots


def best_score(usmo: str, slots: Sequence[tuple[str, str, str]]) -> float:
    if not slots:
        return 0.0
    return max(text_similarity(usmo, text) for _prefix, _ident, text in slots)


def assign_matching_standards(
    rows: Sequence[Mapping[str, Any]], indexes: Sequence[int], slots: Sequence[tuple[str, str, str]]
) -> dict[int, str]:
    """One state prefix per row: the state text that matches that row's USMO.

    A state standard is used once while a row is still waiting. An extra row receives
    its next best state match. Certificate columns are not assigned here.
    """
    ranked: list[tuple[float, int, int, str]] = []
    for index in indexes:
        usmo = str(rows[index].get("usmo") or "")
        for order, (prefix, _ident, text) in enumerate(slots):
            ranked.append((text_similarity(usmo, text), index, order, prefix))
    ranked.sort(key=lambda item: (-item[0], item[1], item[2]))
    assigned: dict[int, str] = {}
    used: set[str] = set()
    for score, index, _order, prefix in ranked:
        if index in assigned or prefix in used or score <= 0:
            continue
        assigned[index] = prefix
        used.add(prefix)
    for index in indexes:
        if index in assigned or not slots:
            continue
        usmo = str(rows[index].get("usmo") or "")
        best = max(enumerate(slots), key=lambda pair: (text_similarity(usmo, pair[1][2]), -pair[0]))
        assigned[index] = best[1][0]
    return assigned
