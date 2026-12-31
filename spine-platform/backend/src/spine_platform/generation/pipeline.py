"""Pure generation steps: prompt, parse, normalise, validate. No database access.

Rules follow the reference app/agents/generation_graph.py:
- Candidate rows only. Nothing here approves, publishes or writes a version status.
- Identifier fields (exam objective, foundation standard, CES code) are kept only when they
  appear verbatim in the source. Anything else is cleared.
- Rows that fail the 14-column contract are dropped with a reason, never repaired silently.
- Duplicate Course_ID_National values inside one reply keep the first row only.
"""

from __future__ import annotations

import json
from typing import Any, Final, Protocol

from spine_platform.export.national import NATIONAL_FIELDS, NATIONAL_HEADER
from spine_platform.spines.authoring import validate_fields
from spine_platform.spines.core import CoreError

HEADER_BY_FIELD: Final[dict[str, str]] = dict(zip(NATIONAL_FIELDS, NATIONAL_HEADER, strict=True))
FIELD_BY_HEADER: Final[dict[str, str]] = {h: f for f, h in HEADER_BY_FIELD.items()}

# Identifier fields the model may only copy from the source, never invent.
SOURCE_BOUND_FIELDS: Final[frozenset[str]] = frozenset(
    {"exam_objective_id", "foundation_standard_ref", "workplace_skill_code"}
)

SYSTEM_PROMPT: Final[str] = (
    "You draft rows for a CTE Spine course outline from the SOURCE text the user provides. "
    "Return ONLY a JSON array of objects. Each object uses exactly these keys: "
    + ", ".join(NATIONAL_HEADER)
    + ". Use empty strings for anything the source does not state. "
    "Never invent identifiers, URIs, USMO codes, standard codes or catalog IDs. "
    "Copy an ID only when it appears verbatim in the source. "
    "Do not include commentary outside the JSON array."
)


class ChatProvider(Protocol):
    """One text completion. The only place a model is called."""

    def complete(self, *, system: str, user: str) -> str: ...


class ProviderNotConfigured(RuntimeError):
    """Raised when no model provider is configured. Safe to show; carries no provider detail."""


class UnconfiguredProvider:
    """Default provider. Fails closed until a model adapter is approved and configured."""

    def complete(self, *, system: str, user: str) -> str:  # noqa: ARG002
        raise ProviderNotConfigured("no generation model provider is configured")


def extract_json_array(text: str) -> list[Any]:
    """Parse the first JSON array in the model output. Returns [] when none parses."""
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end <= start:
        return []
    try:
        parsed = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return []
    return parsed if isinstance(parsed, list) else []


def normalise_row(raw: Any, source_text: str) -> tuple[dict[str, Any] | None, str]:
    """Map one candidate object onto national fields. Returns (row, reason-if-dropped)."""
    if not isinstance(raw, dict):
        return None, "row is not an object"
    texts: dict[str, str] = {}
    for header, value in raw.items():
        if header not in FIELD_BY_HEADER:
            continue  # unknown keys are ignored, not stored
        text = "" if value is None else str(value).strip()
        if FIELD_BY_HEADER[header] in SOURCE_BOUND_FIELDS and text and text not in source_text:
            text = ""  # identifier not present in the source: refuse to keep it
        texts[header] = text
    if not texts.get("Course_ID_National", "").strip():
        return None, "Course_ID_National is missing"
    try:
        values = validate_fields(texts)
    except CoreError as exc:
        return None, exc.message
    return values, ""


def validate_candidates(raw_output: str, source_text: str, *, max_rows: int) -> dict[str, Any]:
    """Turn a model reply into rows plus the reasons for each dropped row."""
    candidates = extract_json_array(raw_output)
    rows: list[dict[str, Any]] = []
    dropped: list[str] = []
    seen: set[str] = set()
    for raw in candidates[:max_rows]:
        row, reason = normalise_row(raw, source_text)
        if row is None:
            dropped.append(reason)
            continue
        course_id = row["course_id_national"]
        if course_id in seen:
            dropped.append(f"duplicate Course_ID_National '{course_id}'")
            continue
        seen.add(course_id)
        rows.append(row)
    if len(candidates) > max_rows:
        dropped.append(f"{len(candidates) - max_rows} rows beyond the {max_rows}-row limit")
    return {"rows": rows, "dropped": dropped}
