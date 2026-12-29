"""Unit tests for the national 14-column contract and mechanical checks."""

from __future__ import annotations

import pytest

from app.services.spine.contract import (
    CSV_HEADER,
    FIELD_TO_HEADER,
    HEADER_TO_FIELD,
    ContractViolation,
    mechanical_check,
    validate_field_write,
)


def _row(**overrides: str) -> dict[str, str]:
    base = {name: "x" for name in FIELD_TO_HEADER}
    base.update(
        course_id_national="C-1",
        course_level="Introductory",
        blooms_level="Apply",
        assessment_method="Quiz",
        suggested_instr_hours="12",
        national_skill_statement="Do the thing",
    )
    base.update(overrides)
    return base


def test_contract_is_exactly_fourteen_columns_in_the_national_order() -> None:
    assert len(CSV_HEADER) == 14
    assert CSV_HEADER[0] == "Course_ID_National"
    assert CSV_HEADER[-1] == "Assessment_Method"
    assert CSV_HEADER[8] == "Workplace_Skill_Code (CES)"
    assert set(HEADER_TO_FIELD) == set(CSV_HEADER)
    assert len(FIELD_TO_HEADER) == 14


def test_clean_row_passes_mechanical_check() -> None:
    report = mechanical_check([_row()])
    assert report.passed
    assert report.total_hours == 12
    assert report.row_count == 1


def test_mechanical_check_reports_duplicate_ids_and_statements() -> None:
    report = mechanical_check(
        [
            _row(course_id_national="C-1", national_skill_statement="Same"),
            _row(course_id_national="C-1", national_skill_statement=" same "),
        ]
    )
    assert not report.passed
    assert any("duplicate ID" in w for w in report.warnings)
    assert any("duplicate skill statement" in w for w in report.warnings)


def test_mechanical_check_flags_invalid_enumerations_and_hours() -> None:
    report = mechanical_check(
        [
            _row(
                course_level="Expert",
                blooms_level="Guess",
                assessment_method="Vibes",
                suggested_instr_hours="soon",
            )
        ]
    )
    joined = " | ".join(report.warnings)
    assert "invalid Course_Level" in joined
    assert "invalid Blooms_Level" in joined
    assert "invalid Assessment_Method" in joined
    assert "non-integer Suggested_Instr_Hours" in joined


def test_mechanical_check_counts_simulation_labs_and_sums_hours() -> None:
    report = mechanical_check(
        [
            _row(
                course_id_national="A",
                national_skill_statement="Run [simulation/lab] drill",
                suggested_instr_hours="5",
            ),
            _row(
                course_id_national="B", national_skill_statement="Plain", suggested_instr_hours="7"
            ),
        ]
    )
    assert report.simulation_lab_count == 1
    assert report.total_hours == 12


def test_write_rejects_invalid_enum_value() -> None:
    with pytest.raises(ContractViolation):
        validate_field_write("course_level", "Expert")


def test_write_accepts_empty_enum_while_drafting() -> None:
    assert validate_field_write("course_level", "   ") == ""


def test_write_rejects_non_numeric_or_excessive_hours() -> None:
    with pytest.raises(ContractViolation):
        validate_field_write("suggested_instr_hours", "12.5")
    with pytest.raises(ContractViolation):
        validate_field_write("suggested_instr_hours", "5000")


def test_write_rejects_overlong_text() -> None:
    with pytest.raises(ContractViolation):
        validate_field_write("national_skill_statement", "x" * 4001)


def test_write_rejects_unknown_field() -> None:
    with pytest.raises(ContractViolation):
        validate_field_write("not_a_column", "x")
