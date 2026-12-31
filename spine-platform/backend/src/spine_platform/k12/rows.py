"""Parse the K-12 model reply into rows. Pure, no model calls.

Ported from the reference ``generation/k12.py`` (``extract_k12_rows``, ``salvage_json_objects``).
Each cited ref is replaced by the exact id and text from the extract (and the verified URI for
a certificate). The model never supplies ids, standard text or URIs.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any

from spine_platform.k12.constants import FLAT_PREFIX, STANDARD_SOURCES

# Every K-12 field a row can carry except usmo_id (set from the USMO registry, not the model).
K12_FIELD_KEYS: tuple[str, ...] = tuple(
    key
    for _, prefix, _, _ in STANDARD_SOURCES
    for key in (f"{prefix}_id", f"{prefix}_text", f"{prefix}_uri", f"{prefix}_relationship")
)
MODEL_FIELD_KEYS = K12_FIELD_KEYS


class K12ParseError(ValueError):
    """The K-12 reply is not the expected JSON. The message is safe to show."""


def salvage_json_objects(text: str, key: str = "rows") -> list[dict[str, Any]]:
    """Complete objects in the ``key`` array of a reply cut off mid-JSON."""
    match = re.search(rf'"{re.escape(key)}"\s*:\s*\[', text or "")
    if not match:
        return []
    decoder = json.JSONDecoder()
    pos = match.end()
    out: list[dict[str, Any]] = []
    while True:
        while pos < len(text) and text[pos] in " \t\r\n,":
            pos += 1
        try:
            obj, pos = decoder.raw_decode(text, pos)
        except json.JSONDecodeError:
            return out
        if isinstance(obj, dict):
            out.append(obj)


def _full_stop(text: Any) -> str:
    """Trimmed text that always ends with a full stop (a USMO or objective is one sentence)."""
    value = str(text or "").strip()
    return value if not value or value[-1] in ".!?" else value + "."


def _objectives(raw: Any, usmo: str) -> list[str]:
    """Trimmed, de-duplicated objectives, each a full sentence; falls back to the USMO."""
    items = raw if isinstance(raw, list) else []
    out: list[str] = []
    for item in items:
        value = _full_stop(item)
        if value and value not in out:
            out.append(value)
    return out or ([_full_stop(usmo)] if usmo else [])


def extract_k12_rows(
    text: str,
    ref_index: Mapping[str, Mapping[str, Any]] | None = None,
    warnings: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Rows from the schema-constrained JSON reply. Blank or duplicate USMOs are dropped.

    A cited ref not in ``ref_index`` is dropped and reported in ``warnings``. Standards URIs stay
    empty; certificate URIs come from the index. One item per source per row: the first wins.
    """
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise K12ParseError(f"K12 output was not valid JSON: {exc.msg}") from exc
    raw_rows = payload.get("rows") if isinstance(payload, dict) else None
    if not isinstance(raw_rows, list):
        raise K12ParseError("K12 output JSON has no 'rows' list")
    index = ref_index or {}
    rows: list[dict[str, Any]] = []
    seen_usmos: set[str] = set()
    for item in raw_rows:
        if not isinstance(item, dict):
            continue
        row: dict[str, Any] = {
            "k12_subject": str(item.get("k12_subject") or "").strip(),
            "usmo": _full_stop(item.get("usmo")),
            "objectives": item.get("objectives", [])
            if isinstance(item.get("objectives"), list)
            else [],
        }
        usmo_key = " ".join(row["usmo"].lower().split())
        if not row["usmo"] or usmo_key in seen_usmos:
            continue
        for key in MODEL_FIELD_KEYS:
            row[key] = ""
        refs_value = item.get("refs")
        raw_refs: list[Any] = refs_value if isinstance(refs_value, list) else []
        cited: list[str] = []
        for raw_ref in raw_refs:
            ref = re.sub(r"\s+", "", str(raw_ref or "")).upper()
            mapped = index.get(ref)
            if mapped is None:
                if ref and warnings is not None:
                    warnings.append(f"Row {len(rows) + 1}: unknown source ref {ref} was dropped")
                continue
            if ref in cited:
                continue
            prefix = mapped["prefix"]
            if row.get(f"{prefix}_id") or row.get(f"{prefix}_text"):
                continue
            row[f"{prefix}_id"] = mapped["id"]
            row[f"{prefix}_text"] = mapped["text"]
            if f"{prefix}_relationship" in K12_FIELD_KEYS:
                row[f"{prefix}_relationship"] = "requires_review"
            if prefix.startswith(FLAT_PREFIX):
                row[f"{prefix}_uri"] = mapped["uri"]
            cited.append(ref)
        seen_usmos.add(usmo_key)
        row["refs"] = cited
        row["usmo_objectives"] = _objectives(
            item.get("objectives", item.get("usmo_objectives")), row["usmo"]
        )
        rows.append(row)
    return rows
