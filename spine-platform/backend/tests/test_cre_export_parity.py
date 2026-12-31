"""CRE 233-column workbook parity (Phase E): the target builder must match the reference golden.

The golden (parity/golden/cre.json) was produced by the reference oracle from
synthetic fixture rows.
This test rebuilds the workbook from the same fixtures through the target's ported builder, and
compares every recorded field, including the full sheet snapshot. No database is used.
"""

import importlib.util
import json
import uuid
from pathlib import Path

from spine_platform.export.cre.builder import build_workbook
from spine_platform.export.cre.constants import CRE_DEFAULT_PROFILE_ID, CRE_DEFAULT_PROFILE_VERSION
from spine_platform.export.cre.profile import load_export_profile
from spine_platform.export.cre.resolve import ResolvedRow

PARITY = Path(__file__).resolve().parents[2] / "parity"


def _oracle():
    spec = importlib.util.spec_from_file_location("parity_oracle", PARITY / "oracle.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _build():
    fixture = json.loads((PARITY / "fixtures.json").read_text(encoding="utf-8"))
    profile = load_export_profile(CRE_DEFAULT_PROFILE_ID, CRE_DEFAULT_PROFILE_VERSION)
    rows = [
        ResolvedRow(source_id=uuid.UUID(row["concept_id"]), values=row["values"])
        for row in fixture["cre_rows"]
    ]
    built = build_workbook(profile, rows)
    return profile, built


def test_cre_workbook_matches_the_reference_golden_exactly():
    profile, built = _build()
    golden = json.loads((PARITY / "golden" / "cre.json").read_text(encoding="utf-8"))
    actual = {
        "profile_id": profile.profile_id,
        "profile_version": profile.profile_version,
        "template_sha256": profile.template_sha256,
        "content_sha256": built.content_sha256,
        "column_count": profile.column_count,
        "header_row": profile.header_row,
        "first_data_row": profile.first_data_row,
        "unresolved_columns": [
            m.column_index for m in profile.physical_columns() if m.field_role == "UNRESOLVED"
        ],
        **_oracle().workbook_snapshot(built.content),
    }
    assert actual == golden


def test_inv2_cre_profile_is_233_columns_with_the_expected_sheets():
    profile, built = _build()
    assert profile.column_count == 233
    golden = json.loads((PARITY / "golden" / "cre.json").read_text(encoding="utf-8"))
    assert golden["sheet_order"] == ["CRE Matrix", "Sheet1"]
    assert golden["sheets"]["Sheet1"]["state"] == "hidden"
