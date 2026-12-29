"""Enrichment graph: spine rows + application-supplied catalog candidates -> proposed identifiers.

Hard rules enforced here:

- The model chooses among candidate refs that the application supplied. It cannot mint an ID,
  URI, USMO code, standard code or catalog ID. A reply that names a ref outside the candidate
  list is dropped, not repaired.
- Only the enrichable identifier fields can be proposed (``ENRICHABLE_FIELDS``). Every other
  column is out of reach of this graph.
- A cell that already holds a value is never overwritten. Users' entries and earlier
  approved content are kept.
- The graph has no node that approves, publishes, or writes a version status. Persistence
  happens in ``app.services.enrichment``, which writes a new DRAFT version only.
- Model calls use the ``enrichment`` purpose, which is Bedrock only (ADR-005, ADR-009).
"""

from __future__ import annotations

from typing import Any, Final, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents.generation_graph import _extract_json_array
from app.services.llm.provider import ChatProvider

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
    "field (the field name given for the candidate), ref (copied exactly), and confidence "
    "(a number from 0 to 1). Do not include commentary outside the JSON array."
)


class Candidate(TypedDict):
    field: str
    ref: str
    title: str


class EnrichmentState(TypedDict, total=False):
    rows: list[dict[str, str]]
    candidates: list[Candidate]
    raw_output: str
    assignments: list[dict[str, Any]]
    dropped: list[str]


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


def _draft(provider: ChatProvider) -> Any:
    def node(state: EnrichmentState) -> EnrichmentState:
        user = build_user_prompt(state.get("rows", []), state.get("candidates", []))
        return {"raw_output": provider.complete(system=SYSTEM_PROMPT, user=user)}

    return node


def _validate(state: EnrichmentState) -> EnrichmentState:
    rows = state.get("rows", [])
    candidates = state.get("candidates", [])
    valid_refs = {(c["field"], c["ref"]) for c in candidates}
    dropped: list[str] = []
    assignments: list[dict[str, Any]] = []
    seen: set[tuple[int, str]] = set()
    for entry in _extract_json_array(state.get("raw_output", "")):
        reason = _check_entry(entry, len(rows), valid_refs)
        if reason:
            dropped.append(reason)
            continue
        row_no = int(entry["row"])
        field = str(entry["field"])
        ref = str(entry["ref"])
        if (row_no, field) in seen:
            dropped.append(f"row {row_no} already has a {field} proposal")
            continue
        current = rows[row_no - 1].get(field, "").strip()
        if current:
            dropped.append(f"row {row_no} {field} is already set; not overwritten")
            continue
        seen.add((row_no, field))
        assignments.append(
            {
                "row": row_no,
                "field": field,
                "value": ref,
                "confidence": float(entry["confidence"]),
            }
        )
    return {"assignments": assignments, "dropped": dropped}


def _check_entry(entry: Any, row_count: int, valid_refs: set[tuple[str, str]]) -> str:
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
    if not isinstance(ref, str) or (field, ref) not in valid_refs:
        return "ref is not one of the supplied candidates"
    confidence = entry.get("confidence")
    if not isinstance(confidence, int | float) or isinstance(confidence, bool):
        return "confidence is not a number"
    if not MIN_CONFIDENCE <= float(confidence) <= 1.0:
        return "confidence is below the minimum"
    return ""


def _entry(state: EnrichmentState) -> str:
    return "validate" if state.get("raw_output") else "draft"


def build_graph(provider: ChatProvider) -> Any:
    """Compile the enrichment graph around one provider. Pure: no database access."""
    builder: StateGraph[EnrichmentState, None, EnrichmentState, EnrichmentState] = StateGraph(
        EnrichmentState
    )
    builder.add_node("draft", _draft(provider))
    builder.add_node("validate", _validate)
    builder.add_conditional_edges(START, _entry, {"draft": "draft", "validate": "validate"})
    builder.add_edge("draft", "validate")
    builder.add_edge("validate", END)
    return builder.compile()


def run_enrichment(
    provider: ChatProvider,
    rows: list[dict[str, str]],
    candidates: list[Candidate],
    *,
    raw_output: str | None = None,
) -> EnrichmentState:
    """Run the graph and return proposed assignments, dropped reasons, and the raw reply.

    ``raw_output`` is a checkpointed reply from an earlier attempt; the model is not called again.
    """
    graph = build_graph(provider)
    initial: EnrichmentState = {"rows": rows, "candidates": candidates}
    if raw_output:
        initial["raw_output"] = raw_output
    result: EnrichmentState = graph.invoke(initial)
    return result
