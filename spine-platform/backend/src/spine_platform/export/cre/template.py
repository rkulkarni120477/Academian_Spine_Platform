"""SHA-pinned CRE template loading and structural validation.

Every structural expectation (sheets, headers, freeze pane, formatting fields,
hidden sheets) is read from the Export Profile. Nothing here writes a workbook.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import openpyxl
from openpyxl.workbook.workbook import Workbook
from openpyxl.worksheet.cell_range import CellRange

from spine_platform.export.cre.constants import CRE_TEMPLATE_SHA256_BY_FILENAME
from spine_platform.export.cre.exceptions import (
    CRE_PROFILE_TEMPLATE_MISMATCH,
    CRE_TEMPLATE_SHA_MISMATCH,
    CRE_TEMPLATE_STRUCTURE_INVALID,
    CreTemplateContractError,
)
from spine_platform.export.cre.profile import ExportProfile

TEMPLATE_DIR_ENV = "CRE_TEMPLATE_DIR"
_BUNDLED_ASSETS_DIR = Path(__file__).resolve().parent / "assets"

_EXCEL_MAX_ROW = 1_048_576
_TEXT_NUMBER_FORMAT = "@"
_DUPLICATE_VALUES_RULE = "duplicateValues"


def verify_profile_template_pairing(profile: ExportProfile) -> None:
    """The profile must name a known template and carry its anchored SHA."""
    anchor = CRE_TEMPLATE_SHA256_BY_FILENAME.get(profile.template_filename)
    if anchor is None or anchor != profile.template_sha256:
        raise CreTemplateContractError(
            CRE_PROFILE_TEMPLATE_MISMATCH,
            f"profile {profile.profile_id} v{profile.profile_version} is not paired with a "
            f"known template (filename {profile.template_filename!r})",
        )


def template_path_for(profile: ExportProfile) -> Path:
    directory = os.environ.get(TEMPLATE_DIR_ENV)
    base = Path(directory) if directory else _BUNDLED_ASSETS_DIR
    return base / profile.template_filename


def verify_template_sha(path: Path, profile: ExportProfile) -> None:
    """Hash the file bytes before any parsing; refuse a mismatched template."""
    if not path.is_file():
        raise CreTemplateContractError(CRE_TEMPLATE_SHA_MISMATCH, f"CRE template not found: {path}")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != profile.template_sha256:
        raise CreTemplateContractError(
            CRE_TEMPLATE_SHA_MISMATCH,
            f"CRE template SHA-256 mismatch (expected {profile.template_sha256}, got {digest})",
        )


def load_template(profile: ExportProfile, path: Path | None = None) -> Workbook:
    """Pairing check, SHA check, parse, then structural validation."""
    verify_profile_template_pairing(profile)
    template = path or template_path_for(profile)
    verify_template_sha(template, profile)
    workbook = openpyxl.load_workbook(template)
    validate_template_structure(workbook, profile)
    return workbook


def _covers_full_column(ranges: list[CellRange], column_index: int, from_row: int) -> bool:
    return any(
        r.min_col <= column_index <= r.max_col
        and r.min_row <= from_row
        and r.max_row >= _EXCEL_MAX_ROW
        for r in ranges
    )


def validate_template_structure(workbook: Workbook, profile: ExportProfile) -> None:
    """Check the workbook against the profile; raise with every violation found."""
    violations: list[str] = []
    structure = profile.structure

    if list(workbook.sheetnames) != list(structure.sheet_order):
        violations.append(f"sheet order {workbook.sheetnames} != {list(structure.sheet_order)}")

    for hidden in structure.hidden_sheets:
        if hidden.name not in workbook.sheetnames:
            violations.append(f"hidden sheet {hidden.name!r} missing")
            continue
        sheet = workbook[hidden.name]
        if sheet.sheet_state != "hidden":
            violations.append(f"sheet {hidden.name!r} is not hidden")
        if (sheet.max_row, sheet.max_column) != (hidden.rows, hidden.columns):
            violations.append(
                f"sheet {hidden.name!r} is {sheet.max_row}x{sheet.max_column}, "
                f"expected {hidden.rows}x{hidden.columns}"
            )

    if profile.sheet_name not in workbook.sheetnames:
        violations.append(f"sheet {profile.sheet_name!r} missing")
        raise CreTemplateContractError(
            CRE_TEMPLATE_STRUCTURE_INVALID, "; ".join(violations), {"violations": violations}
        )
    matrix = workbook[profile.sheet_name]

    if matrix.max_column != profile.column_count:
        violations.append(f"{matrix.max_column} columns, expected {profile.column_count}")

    for mapping in profile.physical_columns():
        actual = matrix.cell(profile.header_row, mapping.column_index).value
        if actual != mapping.header:
            violations.append(
                f"header {mapping.column_letter} ({mapping.key}) is {actual!r}, "
                f"expected {mapping.header!r}"
            )

    for row in matrix.iter_rows(
        min_row=profile.header_row + 1, max_col=profile.column_count, values_only=True
    ):
        if any(value is not None for value in row):
            violations.append("template has values below the header row")
            break

    if matrix.freeze_panes != structure.freeze_panes:
        violations.append(f"freeze panes {matrix.freeze_panes!r} != {structure.freeze_panes!r}")

    duplicate_ranges = [
        cell_range
        for cf in matrix.conditional_formatting
        if any(rule.type == _DUPLICATE_VALUES_RULE for rule in cf.rules)
        for cell_range in cf.sqref.ranges
    ]
    for ref in structure.duplicate_highlight_fields:
        mapping = profile.resolve_field(ref)
        if not _covers_full_column(duplicate_ranges, mapping.column_index, profile.header_row):
            violations.append(f"no duplicate-values rule covers {ref} ({mapping.column_letter})")

    for ref in structure.text_format_fields:
        mapping = profile.resolve_field(ref)
        number_format = matrix.cell(profile.first_data_row, mapping.column_index).number_format
        if number_format != _TEXT_NUMBER_FORMAT:
            violations.append(f"{ref} ({mapping.column_letter}) number format is {number_format!r}")

    if violations:
        raise CreTemplateContractError(
            CRE_TEMPLATE_STRUCTURE_INVALID, "; ".join(violations), {"violations": violations}
        )
