"""Deterministic objective parsers for credential outline pages. Pure: no network, no database.

Ported from the reference credential pipeline (``credential_pipeline.py``). The printed number
is copied from the page, never generated. A section title is a group, not an objective.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

_DOMAIN_HEADING = re.compile(r"(?i)^domain\s+\d+\b")
_TASK_HEADING = re.compile(r"(?i)^task\s+(\d+)\b\s*(.*)$")
_BULLET_CHAR = re.compile(
    r"^[\s\u00a0]*[\u2022\u2023\u2043\u2219\u25e6\u25aa\u25cf\u25cb\u00b7\uf0b7\uf0a7\u2027"
    r"\u2022\u25cf\u25aa\u25e6\u00b7\u2219]\s*(.*)$"
)
_DOT_LEADER = re.compile(r"\.{4,}|\u2026{2,}")
_PAGE_FURNITURE = re.compile(
    r"(?i)(?:all rights reserved|exam content outline|project management institute\b|^\s*\u00a9)"
)
_DOMAIN_PERCENT = re.compile(r"\s*[\u2013\u2014-]\s*\d+(?:\.\d+)?%\s*$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_SPACES = re.compile(r"\s+")

# Printed outline numbers (PMI Project Management Ready): "1.1" is the objective and
# "1.1.1" is the sub-item. A bare "1. Section title" is the group, not an item.
_SECTION_HEADING = re.compile(r"^(\d+)\.\s+(\D.+)$")
_NUMBERED_OBJECTIVE = re.compile(r"^(\d+(?:\.\d+)+)\.?\s+(.+)$")


def _page_furniture(line: str) -> bool:
    """Running header, page number, or contents leader. Not an objective."""
    if _DOT_LEADER.search(line) or _PAGE_FURNITURE.search(line):
        return True
    letters = sum(ch.isalpha() for ch in line)
    return letters < 2


def _bullet_text(line: str) -> str | None:
    matched = _BULLET_CHAR.match(line)
    if matched:
        return matched.group(1).strip()
    # Symbol-font bullets survive PDF extraction as private-use characters.
    if line and ord(line[0]) >= 0xE000:
        return line[1:].lstrip().strip()
    return None


def _domain_label(line: str) -> str:
    label = _DOMAIN_PERCENT.sub("", line)
    return _SPACES.sub(" ", label).strip()


def _clean_statement(text: str) -> str:
    return _SPACES.sub(" ", _CONTROL.sub("", text)).strip()


def task_enabler_items(page_text: str, uri: str = "") -> list[dict[str, str]]:
    """Bullets printed under ``Task 3`` become objectives ``3.1``, ``3.2``, ``3.3``.

    The task sentence itself is not returned. These rows are only the enabler bullets, in page
    order, grouped under the domain heading.
    """
    domain = ""
    task_no = ""
    statement_open = False
    bullet = ""
    pending: list[str] = []
    items: list[dict[str, str]] = []

    def finish_bullet() -> None:
        nonlocal bullet
        text = _clean_statement(bullet)
        if text:
            pending.append(text)
        bullet = ""

    def finish_task() -> None:
        nonlocal task_no, statement_open
        finish_bullet()
        if task_no:
            group = domain or f"Task {task_no}"
            for number, text in enumerate(pending, start=1):
                items.append(
                    {"id": f"{task_no}.{number}", "text": text, "group": group, "uri": uri}
                )
        pending.clear()
        task_no = ""
        statement_open = False

    for raw in page_text.splitlines():
        line = raw.strip()
        if not line or _page_furniture(line):
            continue
        if _DOMAIN_HEADING.match(line):
            finish_task()
            domain = _domain_label(line)
            continue
        task_match = _TASK_HEADING.match(line)
        if task_match:
            finish_task()
            task_no = task_match.group(1)
            rest = task_match.group(2).strip()
            statement_open = bool(rest) and rest[-1] not in ".!?"
            continue
        enabler = _bullet_text(line)
        if enabler is not None and task_no:
            finish_bullet()
            statement_open = False
            bullet = enabler
            continue
        if bullet and bullet[-1] not in ".!?":
            bullet = f"{bullet} {line}"
            continue
        if statement_open and task_no:
            statement_open = line[-1] not in ".!?"
            continue
        if task_no:
            finish_task()
    finish_task()
    return items


def numbered_outline_items(page_text: str, uri: str = "") -> list[dict[str, str]]:
    """Every printed ``1.1`` and ``1.1.1`` line, wrapped lines joined, section line as ``group``."""
    section = ""
    current: dict[str, str] | None = None
    items: list[dict[str, str]] = []

    def finish() -> None:
        nonlocal current
        if not current:
            return
        text = _clean_statement(current["text"])
        if text:
            items.append({**current, "text": text})
        current = None

    for raw in page_text.splitlines():
        line = raw.strip()
        if not line or _page_furniture(line):
            continue
        numbered = _NUMBERED_OBJECTIVE.match(line)
        if numbered:
            finish()
            current = {
                "id": numbered.group(1),
                "text": numbered.group(2).strip(),
                "group": section,
                "uri": uri,
            }
            continue
        if _SECTION_HEADING.match(line):
            finish()
            section = _clean_statement(line)
            continue
        if current and (line[0].islower() or line[0] == "("):
            current["text"] = f"{current['text']} {line}"
    finish()
    return items


def _norm_objective(value: str) -> str:
    return " ".join(value.lower().split())


def _same_objective_copy(kept: str, incoming: str) -> bool:
    """True when two statements are the same objective, including one cut off mid-sentence.

    A finished sentence is not a cut-off copy of a longer one.
    """
    if kept == incoming:
        return True
    short, full = (kept, incoming) if len(incoming) >= len(kept) else (incoming, kept)
    if not short or short[-1] in ".!?":
        return False
    return full.startswith(short.rstrip(" .;,"))


def merge_certificate_items(raw_items: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    """Objectives from every document, de-duplicated, each with its document URL.

    A printed number that starts again in another domain is a different objective, because the
    group is part of the key. The same statement copied twice collapses, and a statement cut off
    at a part boundary keeps its longer copy. A line with no printed number collapses on text.
    """
    items: list[dict[str, str]] = []
    for raw in raw_items:
        text = str(raw.get("text") or "").strip()
        if not text:
            continue
        item_id = str(raw.get("id") or "").strip()
        group = str(raw.get("group") or "").strip()
        uri = str(raw.get("uri") or "")
        norm_text, norm_group = _norm_objective(text), _norm_objective(group)
        if not item_id:
            if any(
                not existing["id"] and _norm_objective(existing["text"]) == norm_text
                for existing in items
            ):
                continue
            items.append({"id": "", "text": text, "group": group, "uri": uri})
            continue
        replaced = False
        for index, existing in enumerate(items):
            if (
                existing["id"].casefold() != item_id.casefold()
                or _norm_objective(existing["group"]) != norm_group
            ):
                continue
            old = _norm_objective(existing["text"])
            if not _same_objective_copy(old, norm_text):
                continue
            if len(norm_text) > len(old):
                items[index] = {
                    "id": item_id,
                    "text": text,
                    "group": group,
                    "uri": uri or existing["uri"],
                }
            replaced = True
            break
        if not replaced:
            items.append({"id": item_id, "text": text, "group": group, "uri": uri})
    return items
