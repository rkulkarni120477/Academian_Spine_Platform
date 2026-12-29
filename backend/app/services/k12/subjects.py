"""K-12 subject normalisation and row grouping. Pure functions."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

_LEADING_OUTLINE = re.compile(r"^(?:\d+|[A-Z])\.\s+")
_DOMAIN_PREFIX = re.compile(r"(?i)^domain\s+")
_OUTCOME_PREFIX = re.compile(r"(?i)^outcome\s+\d+(?:\.\d+)*\.?\s*")
_LEVEL_EDITION = re.compile(r"(?i)^level\s+\d+,\s*\d+\w*\s+edition$")
_PATHWAY_SUFFIX = re.compile(r"(?i)\s+pathway$")
_CLUSTER_SUFFIX = re.compile(r"(?i)\s+career cluster$")


def _same_label(left: str, right: str) -> bool:
    return " ".join(left.casefold().split()) == " ".join(right.casefold().split())


def normalize_k12_subject(name: str, cluster: str = "", pathway: str = "") -> str:
    """A short skill-area name, or empty when ``name`` is a heading or a standard.

    Strips an outline marker, a Domain prefix, an Outcome number, and a Pathway or
    Career Cluster suffix. The cluster name, the pathway name, a level-edition label,
    and a full standard sentence are not subjects.
    """
    original = " ".join(str(name or "").split())
    if not original or _LEVEL_EDITION.match(original) or re.search(r"(?i)career cluster", original):
        return ""
    text = _LEADING_OUTLINE.sub("", original)
    text = _DOMAIN_PREFIX.sub("", text)
    text = _OUTCOME_PREFIX.sub("", text)
    text = _PATHWAY_SUFFIX.sub("", text)
    text = _CLUSTER_SUFFIX.sub("", text).strip(" .")
    if not text or _LEVEL_EDITION.match(text):
        return ""
    if _same_label(text, cluster) or _same_label(text, pathway):
        return ""
    words = text.split()
    if len(words) > 8 or (text.endswith(".") and len(words) > 5):
        return ""
    return text


def normalize_row_subjects(
    rows: Sequence[dict[str, Any]], cluster: str = "", pathway: str = ""
) -> None:
    """Replace a subject when it cleans to a short skill name. Leave the rest."""
    for row in rows:
        cleaned = normalize_k12_subject(str(row.get("k12_subject") or ""), cluster, pathway)
        if cleaned:
            row["k12_subject"] = cleaned


def group_rows_by_subject(rows: list[dict[str, Any]]) -> None:
    """Pull each subject into one block, in the order that subject first appears.

    Within a subject the existing order is kept.
    """
    order: list[str] = []
    buckets: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        subject = str(row.get("k12_subject") or "")
        if subject not in buckets:
            order.append(subject)
            buckets[subject] = []
        buckets[subject].append(row)
    rows[:] = [row for subject in order for row in buckets[subject]]
