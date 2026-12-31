"""Phase A parity: the target export paths must match the reference goldens.

INV-2: the national export is exactly 14 columns; the CRE/USMO export matches the 233-column profile.
Goldens are written by ``generate_goldens.py`` from the read-only reference code.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.parity import capture

GOLDEN = Path(__file__).resolve().parent / "golden"
NATIONAL_COLUMNS = 14
CRE_COLUMNS = 233


@pytest.fixture(scope="module")
def target() -> dict[str, Any]:
    return {
        "national": capture.capture_national(),
        "cre": capture.capture_cre(),
    }


@pytest.fixture(scope="module")
def golden_cre() -> dict[str, Any]:
    return json.loads((GOLDEN / "cre_233col.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def golden_national_xlsx() -> dict[str, Any]:
    return json.loads((GOLDEN / "national_14col_xlsx_cells.json").read_text(encoding="utf-8"))


def test_national_csv_matches_reference_golden(target: dict[str, Any]) -> None:
    expected = (GOLDEN / "national_14col.csv").read_bytes()
    assert target["national"]["csv_bytes"] == expected


def test_national_csv_has_exactly_14_columns(target: dict[str, Any]) -> None:
    header = target["national"]["csv_bytes"].decode("utf-8").splitlines()[0].split(",")
    assert len(header) == NATIONAL_COLUMNS


def test_national_xlsx_cells_match_reference_golden(
    target: dict[str, Any], golden_national_xlsx: dict[str, Any]
) -> None:
    assert target["national"]["xlsx_cells"] == golden_national_xlsx["sheets"]
    assert target["national"]["xlsx_sheet_states"] == golden_national_xlsx["states"]


def test_national_xlsx_spine_sheet_has_exactly_14_columns(target: dict[str, Any]) -> None:
    spine_rows = target["national"]["xlsx_cells"]["Spine"]
    assert all(len(row) == NATIONAL_COLUMNS for row in spine_rows)


def test_national_formula_like_cell_is_neutralised(target: dict[str, Any]) -> None:
    # The fixture has a value starting with "=". The export must not write a live formula.
    cells = [cell for row in target["national"]["xlsx_cells"]["Spine"] for cell in row]
    assert "'=SUM(1,2) risky formula" in cells
    assert "=SUM(1,2) risky formula" not in cells


def test_cre_workbook_matches_reference_golden(target: dict[str, Any], golden_cre: dict[str, Any]) -> None:
    cre = target["cre"]
    assert cre["profile_id"] == golden_cre["profile_id"]
    assert cre["profile_version"] == golden_cre["profile_version"]
    assert cre["content_sha256"] == golden_cre["content_sha256"]
    assert cre["sheet_states"] == golden_cre["sheet_states"]
    assert cre["cells"] == golden_cre["sheets"]


def test_cre_workbook_has_exactly_233_columns(target: dict[str, Any]) -> None:
    matrix = target["cre"]["cells"]["CRE Matrix"]
    assert len(matrix[0]) == CRE_COLUMNS
