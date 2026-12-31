"""Pure enrichment steps: prompt, parse, validate. No database access.

Ported from the reference app/agents/enrichment_graph.py as plain functions (no LangGraph).

- The model chooses among candidate refs the application supplied. A ref that is not in the
  candidate list is dropped, never repaired. The model cannot mint an ID, URI or catalogue ID.
- Only ENRICHABLE_FIELDS can be proposed. Every other column is out of reach.
- A cell that already holds a value is never overwritten.
- An optional model excerpt must appear verbatim in the cited catalogue item title. Without
  one, the title itself is recorded as the evidence excerpt.
- The graph has no node that approves, publishes or writes a version. Persistence and the
  proposal step live in spine_platform.enrichment.service.
"""

from __future__ import annotations

from typing import Any, Final, TypedDict

from spine_platform.generation.pipeline import ChatProvider, extract_json_array
from spine_platform.spines.evidence import excerpt_in_text

ENRICHABLE_FIELDS: Final[frozenset[str]] = frozenset(
    {"exam_objective_id", "foundation_standard_ref"}
)
# Minimum confidence to propose a candidate at all. Below this the model should cite nothing.
MIN_CONFIDENCE: Final[float] = 0.5

SYSTEM_PROMPT: Final[str] = (
    "You match CTE Spine rows to standards and exam objectives. You are given ROWS and "
    "CANDIDATES. Each candidate has a ref (its printed identifier), the field it may fill, and "
    "its title. For each row, cite at most one candidate per field, and only when the candidate "
    "teaches the same skill and topic as the row. Use only refs printed in CANDIDATES. Never "
    "write an identifier that is not in CANDIDATES. When in doubt, cite nothing. "
    "Return ONLY a JSON array. Each entry is an object with keys: row (the row number given), "
    "field (the field name given for the candidate), ref (copied exactly), confidence "
    "(a number from 0 to 1), and optionally excerpt (words copied exactly from the candidate "
    "title that support the match). Do not include commentary outside the JSON array."
)


class EnrichmentModelError(RuntimeError):
    """The model call failed. Carries a fixed message only; provider text is never kept."""


class Candidate(TypedDict):
    field: str
    ref: str
    title: str


def build_user_prompt(rows: list[dict[str, str]], candidates: list[Candidate]) -> str:
    lines = ["ROWS:"]
    for number, row in enumerate(rows, start=1):
        current = ", ".join(f"{name}={row.get(name, '')}" for name in sorted(ENRICHABLE_FIELDS))
        course = row.get("course_id_national", "")
        skill = row.get("national_skill_statement", "")
        lines.append(f"row {number} | course {course} | skill: {skill} | current {current}")
    lines.append("CANDIDATES:")
    for candidate in candidates:
        lines.append(f"ref {candidate['ref']} | field {candidate['field']} | {candidate['title']}")
    return "\n".join(lines)


def _check_entry(entry: Any, row_count: int, valid: dict[tuple[str, str], Candidate]) -> str:
    """Return '' when the entry is usable, otherwise the reason it is dropped."""
    if not isinstance(entry, dict):
        return "entry is not an object"
    row = entry.get("row")
    if not isinstance(row, int) or isinstance(row, bool) or not 1 <= row <= row_count:
        return "row number is out of range"
    field = entry.get("field")
    if field not in ENRICHABLE_FIELDS:
        return f"field '{field}' cannot be enriched"
    ref = entry.get("ref")
    if not isinstance(ref, str) or (field, ref) not in valid:
        return "ref is not one of the supplied candidates"
    confidence = entry.get("confidence")
    if not isinstance(confidence, int | float) or isinstance(confidence, bool):
        return "confidence is not a number"
    if not MIN_CONFIDENCE <= float(confidence) <= 1.0:
        return "confidence is below the minimum"
    return ""


def validate_entries(
    raw_output: str, rows: list[dict[str, str]], candidates: list[Candidate]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Turn a model reply into assignments plus the reasons for each dropped entry."""
    valid: dict[tuple[str, str], Candidate] = {}
    for candidate in candidates:
        valid.setdefault((candidate["field"], candidate["ref"]), candidate)
    assignments: list[dict[str, Any]] = []
    dropped: list[str] = []
    seen: set[tuple[int, str]] = set()
    for entry in extract_json_array(raw_output):
        reason = _check_entry(entry, len(rows), valid)
        if reason:
            dropped.append(reason)
            continue
        row_no = int(entry["row"])
        field = str(entry["field"])
        ref = str(entry["ref"])
        if (row_no, field) in seen:
            dropped.append(f"row {row_no} already has a {field} proposal")
            continue
        if rows[row_no - 1].get(field, "").strip():
            dropped.append(f"row {row_no} {field} is already set; not overwritten")
            continue
        candidate = valid[(field, ref)]
        excerpt = entry.get("excerpt")
        if excerpt is None:
            excerpt = candidate["title"]
        elif not isinstance(excerpt, str) or not excerpt_in_text(excerpt, candidate["title"]):
            dropped.append(f"row {row_no} {field} excerpt is not verbatim in its source")
            continue
        seen.add((row_no, field))
        assignments.append(
            {
                "row": row_no,
                "field": field,
                "ref": ref,
                "confidence": float(entry["confidence"]),
                "excerpt": excerpt,
            }
        )
    return assignments, dropped


def run_enrichment(
    provider: ChatProvider, rows: list[dict[str, str]], candidates: list[Candidate]
) -> dict[str, Any]:
    """Call the model once and validate the reply. Returns assignments and dropped reasons."""
    user = build_user_prompt(rows, candidates)
    try:
        raw = provider.complete(system=SYSTEM_PROMPT, user=user)
    except Exception:
        # Fixed message, no chaining: provider text must not reach stored results or logs.
        raise EnrichmentModelError("enrichment model call failed") from None
    assignments, dropped = validate_entries(raw, rows, candidates)
    return {"assignments": assignments, "dropped": dropped}
