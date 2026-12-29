"""Enrichment graph and generation checkpoint behaviour, with a fake provider. No network or DB."""

from __future__ import annotations

import json

import pytest

from app.agents.enrichment_graph import Candidate, build_user_prompt, run_enrichment
from app.agents.generation_graph import run_generation
from app.services.enrichment.service import parse_bindings
from app.services.spine.authoring import InvalidInputError


class FakeProvider:
    name = "fake"

    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls = 0

    def complete(self, *, system: str, user: str) -> str:
        self.calls += 1
        return self.reply


CANDIDATES: list[Candidate] = [
    {"field": "exam_objective_id", "ref": "EX-100", "title": "Configure a host firewall"},
    {"field": "foundation_standard_ref", "ref": "STD-9", "title": "Network security basics"},
]
ROWS: list[dict[str, str]] = [
    {
        "course_id_national": "CID-1",
        "national_skill_statement": "Configure a host firewall",
        "exam_objective_id": "",
        "foundation_standard_ref": "",
    },
    {
        "course_id_national": "CID-2",
        "national_skill_statement": "Explain network security",
        "exam_objective_id": "EX-OLD",
        "foundation_standard_ref": "",
    },
]


def _entry(row: int, field: str, ref: str, confidence: float = 0.9) -> dict[str, object]:
    return {"row": row, "field": field, "ref": ref, "confidence": confidence}


def test_supplied_candidate_is_proposed_for_empty_cell() -> None:
    reply = json.dumps([_entry(1, "exam_objective_id", "EX-100")])
    state = run_enrichment(FakeProvider(reply), ROWS, CANDIDATES)
    assert state["assignments"] == [
        {"row": 1, "field": "exam_objective_id", "value": "EX-100", "confidence": 0.9}
    ]
    assert state["dropped"] == []


def test_ref_outside_candidates_is_dropped_not_minted() -> None:
    reply = json.dumps([_entry(1, "exam_objective_id", "EX-INVENTED")])
    state = run_enrichment(FakeProvider(reply), ROWS, CANDIDATES)
    assert state["assignments"] == []
    assert "not one of the supplied candidates" in state["dropped"][0]


def test_candidate_for_wrong_field_is_dropped() -> None:
    reply = json.dumps([_entry(1, "foundation_standard_ref", "EX-100")])
    state = run_enrichment(FakeProvider(reply), ROWS, CANDIDATES)
    assert state["assignments"] == []


def test_filled_cell_is_never_overwritten() -> None:
    reply = json.dumps([_entry(2, "exam_objective_id", "EX-100")])
    state = run_enrichment(FakeProvider(reply), ROWS, CANDIDATES)
    assert state["assignments"] == []
    assert "not overwritten" in state["dropped"][0]


def test_non_enrichable_field_is_refused() -> None:
    reply = json.dumps([_entry(1, "course_id_national", "CID-1")])
    state = run_enrichment(FakeProvider(reply), ROWS, CANDIDATES)
    assert state["assignments"] == []
    assert "cannot be enriched" in state["dropped"][0]


def test_low_confidence_and_out_of_range_row_are_dropped() -> None:
    reply = json.dumps(
        [_entry(1, "exam_objective_id", "EX-100", 0.3), _entry(9, "exam_objective_id", "EX-100")]
    )
    state = run_enrichment(FakeProvider(reply), ROWS, CANDIDATES)
    assert state["assignments"] == []
    assert len(state["dropped"]) == 2


def test_one_proposal_per_row_and_field() -> None:
    reply = json.dumps(
        [_entry(1, "exam_objective_id", "EX-100"), _entry(1, "exam_objective_id", "EX-100")]
    )
    state = run_enrichment(FakeProvider(reply), ROWS, CANDIDATES)
    assert len(state["assignments"]) == 1


def test_checkpointed_reply_skips_model_call() -> None:
    provider = FakeProvider("not used")
    reply = json.dumps([_entry(1, "exam_objective_id", "EX-100")])
    state = run_enrichment(provider, ROWS, CANDIDATES, raw_output=reply)
    assert provider.calls == 0
    assert len(state["assignments"]) == 1


def test_prompt_lists_only_supplied_refs_and_rows() -> None:
    prompt = build_user_prompt(ROWS, CANDIDATES)
    assert "ref EX-100" in prompt and "ref STD-9" in prompt
    assert prompt.count("row ") == len(ROWS)


def test_bindings_reject_non_enrichable_field() -> None:
    with pytest.raises(InvalidInputError):
        parse_bindings(
            [{"catalog_version_id": "00000000-0000-0000-0000-000000000001", "field": "usmo_id"}]
        )


def test_bindings_reject_bad_uuid_and_empty_list() -> None:
    with pytest.raises(InvalidInputError):
        parse_bindings([])
    with pytest.raises(InvalidInputError):
        parse_bindings([{"catalog_version_id": "not-a-uuid", "field": "exam_objective_id"}])


def test_generation_checkpoint_skips_model_call() -> None:
    row = {
        "Course_ID_National": "CID-1",
        "Course_Level": "Introductory",
        "Blooms_Level": "Apply",
        "Suggested_Instr_Hours": "10",
        "National_Skill_Statement": "Configure a host firewall",
    }
    provider = FakeProvider("not used")
    state = run_generation(provider, "Source text", max_rows=50, raw_output=json.dumps([row]))
    assert provider.calls == 0
    assert [r["course_id_national"] for r in state["rows"]] == ["CID-1"]
