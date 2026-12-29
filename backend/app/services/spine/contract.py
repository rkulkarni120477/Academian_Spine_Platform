"""The national 14-column Spine contract.

The column order, enumerated values, and mechanical checks are ported from the
reference application (``generation/constants.py`` and ``validation/mechanical.py``).
The contract is fixed: do not add, remove, or reorder columns here without an
approved change.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Final

# Exact CSV header, in the order the national export uses.
CSV_HEADER: Final[tuple[str, ...]] = (
    "Course_ID_National",
    "National_Cluster",
    "National_Pathway",
    "Course_Level",
    "Competency_Domain",
    "National_Skill_Statement",
    "Target_Credential",
    "Exam_Objective_ID",
    "Workplace_Skill_Code (CES)",
    "Required_Tool_Category",
    "Foundation_Standard_Ref",
    "Blooms_Level",
    "Suggested_Instr_Hours",
    "Assessment_Method",
)

# Map each CSV header to its database column name.
HEADER_TO_FIELD: Final[dict[str, str]] = {
    "Course_ID_National": "course_id_national",
    "National_Cluster": "national_cluster",
    "National_Pathway": "national_pathway",
    "Course_Level": "course_level",
    "Competency_Domain": "competency_domain",
    "National_Skill_Statement": "national_skill_statement",
    "Target_Credential": "target_credential",
    "Exam_Objective_ID": "exam_objective_id",
    "Workplace_Skill_Code (CES)": "workplace_skill_code_ces",
    "Required_Tool_Category": "required_tool_category",
    "Foundation_Standard_Ref": "foundation_standard_ref",
    "Blooms_Level": "blooms_level",
    "Suggested_Instr_Hours": "suggested_instr_hours",
    "Assessment_Method": "assessment_method",
}
FIELD_TO_HEADER: Final[dict[str, str]] = {v: k for k, v in HEADER_TO_FIELD.items()}

COURSE_LEVELS: Final[frozenset[str]] = frozenset({"Introductory", "Concentrator", "Capstone"})
VALID_BLOOMS: Final[frozenset[str]] = frozenset(
    {"Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"}
)
VALID_ASSESSMENT: Final[frozenset[str]] = frozenset(
    {
        "Quiz",
        "Exam",
        "Practical",
        "Skills check-off",
        "Check-off",
        "Role-play",
        "Scenario",
        "Case study",
        "Project",
        "Portfolio",
        "Simulation",
        "Drill",
        "Math test",
        "Discussion",
        "Debate",
        "Writing sample",
        "Career project",
        "Career plan",
        "Rubric",
        "Practice exam",
        "Clinical evaluation",
        "Certification",
    }
)

# Fields with a closed set of values. Writes that break these are rejected outright.
ENUMERATED_FIELDS: Final[dict[str, frozenset[str]]] = {
    "course_level": COURSE_LEVELS,
    "blooms_level": VALID_BLOOMS,
    "assessment_method": VALID_ASSESSMENT,
}

MAX_FIELD_CHARS: Final[int] = 4000
MAX_HOURS: Final[int] = 1000


class ContractViolation(ValueError):
    """A single write broke the national contract. Message is safe to show the caller."""


def validate_field_write(name: str, value: str) -> str:
    """Validate one field on write. Returns the normalized value or raises."""
    if name not in FIELD_TO_HEADER:
        raise ContractViolation(f"unknown field '{name}'")
    if len(value) > MAX_FIELD_CHARS:
        raise ContractViolation(f"{FIELD_TO_HEADER[name]} exceeds {MAX_FIELD_CHARS} characters")
    text = value.strip()
    if name in ENUMERATED_FIELDS and text and text not in ENUMERATED_FIELDS[name]:
        raise ContractViolation(f"{FIELD_TO_HEADER[name]} has an invalid value")
    if name == "suggested_instr_hours" and text and (not text.isdigit() or int(text) > MAX_HOURS):
        raise ContractViolation(
            f"Suggested_Instr_Hours must be a whole number from 0 to {MAX_HOURS}"
        )
    return text


@dataclass
class MechanicalReport:
    row_count: int = 0
    total_hours: int = 0
    simulation_lab_count: int = 0
    warnings: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.warnings


def mechanical_check(rows: Sequence[Mapping[str, str]]) -> MechanicalReport:
    """Port of the reference's deterministic checks. Advisory: it reports, it never repairs."""
    report = MechanicalReport(row_count=len(rows))
    seen_ids: set[str] = set()
    seen_statements: set[str] = set()

    for row in rows:
        course_id = row.get("course_id_national", "")
        label = course_id or "(no id)"
        if any(not (row.get(name, "") or "").strip() for name in FIELD_TO_HEADER):
            report.warnings.append(f"{label}: empty column(s)")
        if row.get("course_level", "") not in COURSE_LEVELS:
            report.warnings.append(f"{label}: invalid Course_Level")
        if row.get("blooms_level", "") not in VALID_BLOOMS:
            report.warnings.append(f"{label}: invalid Blooms_Level")
        if row.get("assessment_method", "") not in VALID_ASSESSMENT:
            report.warnings.append(f"{label}: invalid Assessment_Method")
        if course_id in seen_ids:
            report.warnings.append(f"duplicate ID {course_id}")
        seen_ids.add(course_id)

        statement = row.get("national_skill_statement", "")
        normalized = statement.strip().lower()
        if normalized in seen_statements:
            report.warnings.append(f"{label}: duplicate skill statement")
        seen_statements.add(normalized)

        if "[simulation/lab]" in statement:
            report.simulation_lab_count += 1
        hours = row.get("suggested_instr_hours", "")
        if hours.strip().isdigit():
            report.total_hours += int(hours)
        else:
            report.warnings.append(f"{label}: non-integer Suggested_Instr_Hours")
    return report
