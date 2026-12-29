"""Pure matching rules for legacy backfill (P9). No database.

Synthetic fixtures only; uuids are generated in-test and represent nothing real.
"""

from __future__ import annotations

import uuid

from app.services.backfill.legacy import ORIGIN, match_row


def test_exact_match_on_either_field() -> None:
    item_a, item_b = uuid.uuid4(), uuid.uuid4()
    index = {"TEST-OBJ-1": [item_a], "TEST-FND-1": [item_b]}
    hits = match_row(
        {"exam_objective_id": "TEST-OBJ-1", "foundation_standard_ref": "TEST-FND-1"}, index
    )
    assert ("exam_objective_id", "EXAM_OBJECTIVE", item_a) in hits
    assert ("foundation_standard_ref", "FOUNDATION_STANDARD", item_b) in hits


def test_no_fuzzy_or_case_folded_matching() -> None:
    index = {"TEST-OBJ-1": [uuid.uuid4()]}
    assert match_row({"exam_objective_id": "test-obj-1"}, index) == []
    assert match_row({"exam_objective_id": " TEST-OBJ-1"}, index) == []


def test_empty_values_never_match() -> None:
    index = {"": [uuid.uuid4()]}
    assert match_row({"exam_objective_id": "", "foundation_standard_ref": ""}, index) == []


def test_origin_is_legacy_backfill() -> None:
    assert ORIGIN == "LEGACY_BACKFILL"
