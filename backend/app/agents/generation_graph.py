"""Generation graph: source text -> draft rows -> contract validation -> mechanical check.

Hard rules enforced here:

- The graph returns candidate rows only. It has no node that approves, publishes, or writes
  a version status. Persistence happens in ``app.services.generation``.
- The model must not mint USMO, standard, catalog IDs or URIs. Identifier fields are copied
  only when they appear verbatim in the source text; anything else is dropped.
- Rows that fail the 14-column contract are dropped and reported, never repaired silently.
"""

from __future__ import annotations

import json
from typing import Any, Final, TypedDict

from langgraph.graph import END, START, StateGraph

from app.services.llm.provider import ChatProvider
from app.services.spine.contract import (
    CSV_HEADER,
    FIELD_TO_HEADER,
    HEADER_TO_FIELD,
    ContractViolation,
    MechanicalReport,
    mechanical_check,
    validate_field_write,
)

# Identifier fields the model may only copy from the source, never invent.
SOURCE_BOUND_FIELDS: Final[frozenset[str]] = frozenset(
    {"exam_objective_id", "foundation_standard_ref", "workplace_skill_code_ces"}
)

SYSTEM_PROMPT: Final[str] = (
    "You draft rows for a CTE Spine course outline from the SOURCE text the user provides. "
    "Return ONLY a JSON array of objects. Each object uses exactly these keys: "
    + ", ".join(CSV_HEADER)
    + ". Use empty strings for anything the source does not state. "
    "Never invent identifiers, URIs, USMO codes, standard codes or catalog IDs. "
    "Copy an ID only when it appears verbatim in the source. "
    "Do not include commentary outside the JSON array."
)


class GenerationState(TypedDict, total=False):
    source_text: str
    max_rows: int
    raw_output: str
    rows: list[dict[str, str]]
    dropped: list[str]
    report: dict[str, Any]


def _extract_json_array(text: str) -> list[Any]:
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


def _normalise_row(raw: Any, source_text: str) -> tuple[dict[str, str] | None, str]:
    """Map one candidate object onto contract fields. Returns (row, reason-if-dropped)."""
    if not isinstance(raw, dict):
        return None, "row is not an object"
    values: dict[str, str] = {}
    for header, value in raw.items():
        field_name = HEADER_TO_FIELD.get(str(header))
        if field_name is None:
            continue  # unknown keys are ignored, not stored
        text = "" if value is None else str(value).strip()
        if field_name in SOURCE_BOUND_FIELDS and text and text not in source_text:
            text = ""  # identifier not present in the source: refuse to keep it
        try:
            values[field_name] = validate_field_write(field_name, text)
        except ContractViolation as exc:
            return None, str(exc)
    if not values.get("course_id_national", "").strip():
        return None, "Course_ID_National is missing"
    return values, ""


def _draft(provider: ChatProvider) -> Any:
    def node(state: GenerationState) -> GenerationState:
        user = "SOURCE:\n" + state["source_text"]
        raw_output = provider.complete(system=SYSTEM_PROMPT, user=user)
        return {"raw_output": raw_output}

    return node


def _validate(state: GenerationState) -> GenerationState:
    candidates = _extract_json_array(state.get("raw_output", ""))
    max_rows = state.get("max_rows", 200)
    rows: list[dict[str, str]] = []
    dropped: list[str] = []
    seen: set[str] = set()
    for raw in candidates[:max_rows]:
        row, reason = _normalise_row(raw, state["source_text"])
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


def _check(state: GenerationState) -> GenerationState:
    rows = state.get("rows", [])
    report: MechanicalReport = mechanical_check([_as_headers(r) for r in rows])
    return {
        "report": {
            "row_count": report.row_count,
            "total_hours": report.total_hours,
            "warnings": list(report.warnings),
            "passed": report.passed,
        }
    }


def _as_headers(row: dict[str, str]) -> dict[str, str]:
    return {FIELD_TO_HEADER[name]: value for name, value in row.items()}


def _entry(state: GenerationState) -> str:
    """Start at validation when a checkpointed model reply is supplied (job retry)."""
    return "validate" if state.get("raw_output") else "draft"


def build_graph(provider: ChatProvider) -> Any:
    """Compile the generation graph around one provider. Pure: no database access."""
    builder: StateGraph[GenerationState, None, GenerationState, GenerationState] = StateGraph(
        GenerationState
    )
    builder.add_node("draft", _draft(provider))
    builder.add_node("validate", _validate)
    builder.add_node("check", _check)
    builder.add_conditional_edges(START, _entry, {"draft": "draft", "validate": "validate"})
    builder.add_edge("draft", "validate")
    builder.add_edge("validate", "check")
    builder.add_edge("check", END)
    return builder.compile()


def run_generation(
    provider: ChatProvider,
    source_text: str,
    *,
    max_rows: int,
    raw_output: str | None = None,
) -> GenerationState:
    """Run the graph and return the final state (rows, dropped reasons, report, raw reply).

    ``raw_output`` is a checkpointed model reply from an earlier attempt. When given, the model
    is not called again and the reply is validated as-is.
    """
    graph = build_graph(provider)
    initial: GenerationState = {"source_text": source_text, "max_rows": max_rows}
    if raw_output:
        initial["raw_output"] = raw_output
    result: GenerationState = graph.invoke(initial)
    return result
