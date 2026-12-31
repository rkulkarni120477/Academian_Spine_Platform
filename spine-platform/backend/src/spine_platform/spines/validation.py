"""Mechanical validation of a version (port of the reference contract.mechanical_check).

Advisory: it reports and never repairs. The reference checks all 233 CRE fields; the target
stores only the 14 national columns, so this check covers those. See DECISIONS-LOG.md.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from spine_platform.export.national import NATIONAL_FIELDS

COURSE_LEVELS = frozenset({"Introductory", "Concentrator", "Capstone"})
VALID_BLOOMS = frozenset({"Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"})
VALID_ASSESSMENT = frozenset(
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


@dataclass
class MechanicalReport:
    row_count: int = 0
    total_hours: int = 0
    simulation_lab_count: int = 0
    warnings: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.warnings


def mechanical_check(rows: Sequence[Mapping[str, object]]) -> MechanicalReport:
    report = MechanicalReport(row_count=len(rows))
    seen_ids: set[str] = set()
    seen_statements: set[str] = set()
    for row in rows:
        course_id = str(row.get("course_id_national", "") or "")
        label = course_id or "(no id)"
        if any(not str(row.get(name, "") or "").strip() for name in NATIONAL_FIELDS):
            report.warnings.append(f"{label}: empty column(s)")
        if row.get("course_level") not in COURSE_LEVELS:
            report.warnings.append(f"{label}: invalid Course_Level")
        if row.get("blooms_level") not in VALID_BLOOMS:
            report.warnings.append(f"{label}: invalid Blooms_Level")
        if row.get("assessment_method") not in VALID_ASSESSMENT:
            report.warnings.append(f"{label}: invalid Assessment_Method")
        if course_id in seen_ids:
            report.warnings.append(f"duplicate ID {course_id}")
        seen_ids.add(course_id)

        statement = str(row.get("national_skill_statement", "") or "")
        normalized = statement.strip().lower()
        if normalized in seen_statements:
            report.warnings.append(f"{label}: duplicate skill statement")
        seen_statements.add(normalized)

        if "[simulation/lab]" in statement:
            report.simulation_lab_count += 1
        hours = str(row.get("suggested_instr_hours", "") or "")
        if hours.strip().isdigit():
            report.total_hours += int(hours)
        else:
            report.warnings.append(f"{label}: non-integer Suggested_Instr_Hours")
    return report
