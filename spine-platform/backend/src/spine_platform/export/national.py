"""Canonical 14-column national Spine CSV export (INV-2). Ported from the reference CSV builder.

Only the CSV form is ported in this slice. The XLSX form also needs the reference mechanical
self-check sheet and is not yet ported; the route reports that explicitly.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence

NATIONAL_HEADER: tuple[str, ...] = (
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

# Persisted spine_rows column names, in export order.
NATIONAL_FIELDS: tuple[str, ...] = (
    "course_id_national",
    "national_cluster",
    "national_pathway",
    "course_level",
    "competency_domain",
    "national_skill_statement",
    "target_credential",
    "exam_objective_id",
    "workplace_skill_code",
    "required_tool_category",
    "foundation_standard_ref",
    "blooms_level",
    "suggested_instr_hours",
    "assessment_method",
)

CSV_MEDIA_TYPE = "text/csv; charset=utf-8"
_FORMULA_PREFIXES = frozenset({"=", "+", "-", "@"})

if len(NATIONAL_HEADER) != len(NATIONAL_FIELDS) or len(NATIONAL_FIELDS) != 14:
    raise RuntimeError("National export contract must have exactly 14 columns")


def export_safe_cell(value: object | None) -> str:
    """Neutralise spreadsheet formulas by prefixing a single quote, as the reference does."""
    if value is None:
        return ""
    text = value if isinstance(value, str) else str(value)
    if text and text[0] in _FORMULA_PREFIXES:
        return f"'{text}"
    return text


def build_national_csv(field_rows: Sequence[Sequence[object | None]]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow([export_safe_cell(name) for name in NATIONAL_HEADER])
    for row in field_rows:
        if len(row) != 14:
            raise ValueError("every national export row must have exactly 14 values")
        writer.writerow([export_safe_cell(cell) for cell in row])
    return buffer.getvalue().encode("utf-8")


def row_values(row: dict) -> list[str]:
    """Map one persisted row (a mapping keyed by spine_rows column) to the 14 export cells."""
    values = [row[name] for name in NATIONAL_FIELDS]
    values[12] = str(values[12])  # suggested_instr_hours is an integer column
    return values
