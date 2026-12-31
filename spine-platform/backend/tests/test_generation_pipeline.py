"""Generation pipeline rules (Phase E): pure functions, no database."""

import json

import pytest

from spine_platform.export.national import NATIONAL_HEADER
from spine_platform.generation.pipeline import (
    SYSTEM_PROMPT,
    ProviderNotConfigured,
    UnconfiguredProvider,
    extract_json_array,
    validate_candidates,
)

SOURCE = "Learners compare cluster outcomes. The exam objective is EXAM-100."


def _reply(*rows) -> str:
    return "Here you go:\n" + json.dumps(list(rows)) + "\nThanks."


def test_extracts_the_first_json_array_and_ignores_prose():
    assert extract_json_array(_reply({"a": 1})) == [{"a": 1}]
    assert extract_json_array("no array here") == []
    assert extract_json_array("[not json") == []


def test_keeps_valid_rows_and_clears_identifiers_absent_from_the_source():
    reply = _reply(
        {
            "Course_ID_National": "GEN-1",
            "National_Skill_Statement": "Compare clusters",
            "Suggested_Instr_Hours": "12",
            "Exam_Objective_ID": "EXAM-100",  # verbatim in source: kept
        },
        {
            "Course_ID_National": "GEN-2",
            "Suggested_Instr_Hours": "8",
            "Foundation_Standard_Ref": "INVENTED-9",  # not in source: cleared
        },
    )
    outcome = validate_candidates(reply, SOURCE, max_rows=50)
    assert [r["course_id_national"] for r in outcome["rows"]] == ["GEN-1", "GEN-2"]
    assert outcome["rows"][0]["exam_objective_id"] == "EXAM-100"
    assert outcome["rows"][1]["foundation_standard_ref"] == ""


def test_drops_rows_that_fail_the_contract_with_a_reason():
    reply = _reply(
        {"Course_ID_National": "GEN-1", "Course_Level": "Not a level"},
        {"Course_ID_National": "GEN-2", "Suggested_Instr_Hours": "5000"},
        {"National_Skill_Statement": "no course id"},
        "not an object",
    )
    outcome = validate_candidates(reply, SOURCE, max_rows=50)
    assert outcome["rows"] == []
    assert len(outcome["dropped"]) == 4


def test_duplicate_course_ids_keep_the_first_row_only():
    reply = _reply(
        {"Course_ID_National": "GEN-1", "National_Skill_Statement": "first"},
        {"Course_ID_National": "GEN-1", "National_Skill_Statement": "second"},
    )
    outcome = validate_candidates(reply, SOURCE, max_rows=50)
    assert [r["national_skill_statement"] for r in outcome["rows"]] == ["first"]
    assert any("duplicate" in reason for reason in outcome["dropped"])


def test_row_limit_is_enforced_and_reported():
    reply = _reply(*[{"Course_ID_National": f"GEN-{i}"} for i in range(5)])
    outcome = validate_candidates(reply, SOURCE, max_rows=3)
    assert len(outcome["rows"]) == 3
    assert any("beyond the 3-row limit" in reason for reason in outcome["dropped"])


def test_unknown_keys_are_ignored_not_stored():
    reply = _reply({"Course_ID_National": "GEN-1", "Injected_Column": "x"})
    outcome = validate_candidates(reply, SOURCE, max_rows=50)
    assert outcome["rows"][0] == {"course_id_national": "GEN-1"}


def test_the_default_provider_fails_closed():
    with pytest.raises(ProviderNotConfigured):
        UnconfiguredProvider().complete(system=SYSTEM_PROMPT, user="x")


def test_the_prompt_lists_the_fourteen_national_headers():
    for header in NATIONAL_HEADER:
        assert header in SYSTEM_PROMPT
