"""Generation graph behaviour with a fake provider. No network, no database."""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.agents.generation_graph import build_graph, run_generation

SOURCE = (
    "Cybersecurity pathway. Exam objective EX-100 covers firewall configuration. "
    "Students configure a host firewall in a lab."
)


class FakeProvider:
    name = "fake"

    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls: list[tuple[str, str]] = []

    def complete(self, *, system: str, user: str) -> str:
        self.calls.append((system, user))
        return self.reply


def _row(course_id: str, **extra: str) -> dict[str, str]:
    base = {
        "Course_ID_National": course_id,
        "Course_Level": "Introductory",
        "Blooms_Level": "Apply",
        "Suggested_Instr_Hours": "10",
        "National_Skill_Statement": "Configure a host firewall",
    }
    base.update(extra)
    return base


def test_valid_rows_are_kept_and_checked() -> None:
    reply = json.dumps([_row("CID-1"), _row("CID-2")])
    state = run_generation(FakeProvider(reply), SOURCE, max_rows=50)
    assert [r["course_id_national"] for r in state["rows"]] == ["CID-1", "CID-2"]
    assert state["report"]["row_count"] == 2
    assert state["dropped"] == []


def test_identifier_not_in_source_is_blanked_not_kept() -> None:
    reply = json.dumps([_row("CID-1", Exam_Objective_ID="EX-999-INVENTED")])
    state = run_generation(FakeProvider(reply), SOURCE, max_rows=50)
    assert state["rows"][0]["exam_objective_id"] == ""


def test_identifier_present_in_source_is_kept() -> None:
    reply = json.dumps([_row("CID-1", Exam_Objective_ID="EX-100")])
    state = run_generation(FakeProvider(reply), SOURCE, max_rows=50)
    assert state["rows"][0]["exam_objective_id"] == "EX-100"


def test_invalid_enumerated_value_drops_row_with_reason() -> None:
    reply = json.dumps([_row("CID-1", Blooms_Level="Dance"), _row("CID-2")])
    state = run_generation(FakeProvider(reply), SOURCE, max_rows=50)
    assert [r["course_id_national"] for r in state["rows"]] == ["CID-2"]
    assert len(state["dropped"]) == 1


def test_duplicate_and_missing_course_ids_are_dropped() -> None:
    reply = json.dumps([_row("CID-1"), _row("CID-1"), {"National_Skill_Statement": "x"}])
    state = run_generation(FakeProvider(reply), SOURCE, max_rows=50)
    assert len(state["rows"]) == 1
    assert len(state["dropped"]) == 2


def test_row_limit_is_enforced() -> None:
    reply = json.dumps([_row(f"CID-{i}") for i in range(5)])
    state = run_generation(FakeProvider(reply), SOURCE, max_rows=3)
    assert len(state["rows"]) == 3
    assert any("row limit" in reason for reason in state["dropped"])


def test_unparseable_output_yields_no_rows() -> None:
    state = run_generation(FakeProvider("I cannot help with that."), SOURCE, max_rows=50)
    assert state.get("rows") == []


def test_unknown_keys_are_ignored() -> None:
    reply = json.dumps([_row("CID-1", Invented_Column="zzz")])
    state = run_generation(FakeProvider(reply), SOURCE, max_rows=50)
    assert "invented_column" not in state["rows"][0]


def test_source_is_sent_to_the_model_with_the_contract_prompt() -> None:
    provider = FakeProvider("[]")
    run_generation(provider, SOURCE, max_rows=50)
    system, user = provider.calls[0]
    assert "Never invent identifiers" in system
    assert user.endswith(SOURCE)


def test_graph_has_no_approve_or_publish_node() -> None:
    graph = build_graph(FakeProvider("[]")).get_graph()
    names: set[str] = {str(node_id) for node_id in graph.nodes}
    assert names >= {"draft", "validate", "check"}
    forbidden = {n for n in names if any(w in n.lower() for w in ("approve", "publish"))}
    assert forbidden == set()


@pytest.mark.parametrize("bad", [None, "", "not json", "[{"])
def test_malformed_replies_do_not_raise(bad: Any) -> None:
    state = run_generation(FakeProvider(bad or ""), SOURCE, max_rows=10)
    assert state.get("rows") == []
