"""P6 CRE workbook builder (master plan 6.1, 6.3, ADR-CRE-011, ADR-CRE-015, 0c.17).

Fills the SHA-verified template of the selected Export Profile from resolved
logical values. Every physical position comes from the profile: this module
contains no column letters, indexes, or headers, and no state- or
provider-specific branch. One loop over the profile's mappings handles all 78
groups. ``unresolved`` fields are never written.

After population the workbook is checked against the profile (P6-7): sheet
order, the hidden ``Sheet1`` (still hidden, same size, and cell-for-cell
identical to the template), 233 columns, exact headers, freeze pane, the
duplicate-values rule, and text formats. The saved bytes are then read back
and must carry exactly the populated values; the content hash comes from them.
"""

from __future__ import annotations

import hashlib
import io
import json
from dataclasses import dataclass
from typing import Any

import openpyxl
from openpyxl.workbook.workbook import Workbook

from spine_platform.export.cre.exceptions import (
    CRE_TEMPLATE_STRUCTURE_INVALID,
    CreTemplateContractError,
)
from spine_platform.export.cre.profile import UNRESOLVED_ROLE, ExportProfile
from spine_platform.export.cre.resolve import ResolvedRow
from spine_platform.export.cre.template import (
    _DUPLICATE_VALUES_RULE,
    _covers_full_column,
    load_template,
)
from spine_platform.export.safety import export_safe_cell

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@dataclass(frozen=True)
class BuiltWorkbook:
    content: bytes
    output_sha256: str
    content_sha256: str


def _hidden_sheet_values(
    workbook: Workbook, profile: ExportProfile
) -> dict[str, list[tuple[Any, ...]]]:
    return {
        spec.name: [tuple(row) for row in workbook[spec.name].iter_rows(values_only=True)]
        for spec in profile.structure.hidden_sheets
    }


def logical_content(workbook: Workbook, profile: ExportProfile) -> list[list[str]]:
    """Every data row's cell values in physical column order, read back from the workbook."""
    sheet = workbook[profile.sheet_name]
    columns = [m.column_index for m in profile.physical_columns()]
    rows = []
    for row in sheet.iter_rows(
        min_row=profile.first_data_row, max_col=profile.column_count, values_only=True
    ):
        if all(value is None for value in row):
            continue
        cells = [row[c - 1] if c <= len(row) else None for c in columns]
        rows.append(["" if value is None else str(value) for value in cells])
    return rows


def content_hash(profile: ExportProfile, rows: list[list[str]]) -> str:
    """P6-4: SHA-256 of the canonical cell values, independent of XLSX packaging."""
    canonical = json.dumps(
        {
            "profile_id": profile.profile_id,
            "profile_version": profile.profile_version,
            "template_sha256": profile.template_sha256,
            "rows": rows,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_workbook(profile: ExportProfile, rows: list[ResolvedRow]) -> BuiltWorkbook:
    workbook = load_template(profile)  # pairing + SHA + structure checks before any write
    template_hidden = _hidden_sheet_values(workbook, profile)
    sheet = workbook[profile.sheet_name]
    mappings = [m for m in profile.physical_columns() if m.field_role != UNRESOLVED_ROLE]
    formats = {
        m.column_index: sheet.cell(profile.first_data_row, m.column_index).number_format
        for m in mappings
    }
    for offset, row in enumerate(rows):
        row_index = profile.first_data_row + offset
        for mapping in mappings:
            value = row.values.get(f"{mapping.group_key}.{mapping.name}", "")
            if not value:
                continue  # empty mapping -> blank cell, never "N/A" (6.3)
            cell = sheet.cell(row_index, mapping.column_index)
            cell.value = export_safe_cell(value)
            cell.number_format = formats[mapping.column_index]
    validate_populated_workbook(workbook, profile, template_hidden, expected_rows=len(rows))
    expected = logical_content(workbook, profile)
    buffer = io.BytesIO()
    workbook.save(buffer)
    content = buffer.getvalue()
    saved = verify_serialized(content, profile, expected)
    return BuiltWorkbook(
        content=content,
        output_sha256=hashlib.sha256(content).hexdigest(),
        content_sha256=content_hash(profile, saved),
    )


def verify_serialized(
    content: bytes, profile: ExportProfile, expected: list[list[str]]
) -> list[list[str]]:
    """Read the saved bytes back (streaming) and confirm sheets, headers, and every cell value.

    The full structural check runs on the populated workbook; this proves the
    serialized artifact carries exactly those values, and the content hash is
    computed from what was written.
    """
    saved = openpyxl.load_workbook(io.BytesIO(content), read_only=True)
    try:
        violations: list[str] = []
        if list(saved.sheetnames) != list(profile.structure.sheet_order):
            violations.append(f"saved sheet order {saved.sheetnames}")
        sheet = saved[profile.sheet_name]
        header = next(
            sheet.iter_rows(
                min_row=profile.header_row,
                max_row=profile.header_row,
                max_col=profile.column_count,
                values_only=True,
            )
        )
        if [header[m.column_index - 1] for m in profile.physical_columns()] != [
            m.header for m in profile.physical_columns()
        ]:
            violations.append("saved headers differ from the profile")
        values = logical_content(saved, profile)
        if values != expected:
            violations.append("saved cell values differ from the populated workbook")
        if violations:
            raise CreTemplateContractError(
                CRE_TEMPLATE_STRUCTURE_INVALID, "; ".join(violations), {"violations": violations}
            )
        return values
    finally:
        saved.close()


def validate_populated_workbook(
    workbook: Workbook,
    profile: ExportProfile,
    template_hidden: dict[str, list[tuple[Any, ...]]],
    *,
    expected_rows: int,
) -> None:
    """Structural validation after population (6.1, P6-7)."""
    violations: list[str] = []
    structure = profile.structure
    if list(workbook.sheetnames) != list(structure.sheet_order):
        violations.append(f"sheet order {workbook.sheetnames} != {list(structure.sheet_order)}")
    for spec in structure.hidden_sheets:
        if spec.name not in workbook.sheetnames:
            violations.append(f"hidden sheet {spec.name!r} missing")
            continue
        hidden = workbook[spec.name]
        if hidden.sheet_state != "hidden":
            violations.append(f"sheet {spec.name!r} is not hidden")
        if (hidden.max_row, hidden.max_column) != (spec.rows, spec.columns):
            violations.append(f"sheet {spec.name!r} changed size")
        if [tuple(r) for r in hidden.iter_rows(values_only=True)] != template_hidden[spec.name]:
            violations.append(f"sheet {spec.name!r} content changed")
    if profile.sheet_name not in workbook.sheetnames:
        raise CreTemplateContractError(
            CRE_TEMPLATE_STRUCTURE_INVALID, f"sheet {profile.sheet_name!r} missing"
        )
    matrix = workbook[profile.sheet_name]
    if matrix.max_column != profile.column_count:
        violations.append(f"{matrix.max_column} columns, expected {profile.column_count}")
    for mapping in profile.physical_columns():
        if matrix.cell(profile.header_row, mapping.column_index).value != mapping.header:
            violations.append(f"header {mapping.key} changed")
    if matrix.freeze_panes != structure.freeze_panes:
        violations.append(f"freeze panes {matrix.freeze_panes!r} != {structure.freeze_panes!r}")
    duplicate_ranges = [
        r
        for cf in matrix.conditional_formatting
        if any(rule.type == _DUPLICATE_VALUES_RULE for rule in cf.rules)
        for r in cf.sqref.ranges
    ]
    for ref in structure.duplicate_highlight_fields:
        if not _covers_full_column(
            duplicate_ranges, profile.resolve_field(ref).column_index, profile.header_row
        ):
            violations.append(f"duplicate-values rule lost for {ref}")
    for ref in structure.text_format_fields:
        column = profile.resolve_field(ref).column_index
        for row in range(profile.first_data_row, profile.first_data_row + max(expected_rows, 1)):
            if matrix.cell(row, column).number_format != "@":
                violations.append(f"{ref} row {row} is not text formatted")
                break
    if len(logical_content(workbook, profile)) != expected_rows:
        violations.append("row count differs from the resolved rows")
    if violations:
        raise CreTemplateContractError(
            CRE_TEMPLATE_STRUCTURE_INVALID, "; ".join(violations), {"violations": violations}
        )
