"""Unit tests for K-12 fill_missed_sources and repair_usmo_wording with a fake provider.

No model calls: the provider returns canned JSON. Ids and texts always come from the
ref index; the fake cannot mint them.
"""

from __future__ import annotations

import json
from typing import Any

from app.services.k12.fill import fill_missed_sources, repair_usmo_wording


class FakeProvider:
    name = "fake"

    def __init__(self, replies: list[Any]) -> None:
        self.replies = list(replies)
        self.calls: list[tuple[str, str]] = []

    def complete(self, *, system: str, user: str) -> str:
        self.calls.append((system, user))
        if not self.replies:
            raise AssertionError("unexpected extra model call")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, str) else json.dumps(reply)


def _row(usmo: str, subject: str = "Safety", refs: list[str] | None = None) -> dict[str, Any]:
    return {
        "k12_subject": subject,
        "usmo": usmo,
        "refs": list(refs or []),
        "advance_cte_id": "adv-1",
        "advance_cte_text": "Identify workplace hazards.",
        "advance_cte_relationship": "requires_review",
    }


def _ca_extract(items: list[tuple[str, str]]) -> dict[str, Any]:
    """Items as (text, unused). The id is numbered id-1, id-2, ... to match REF_INDEX."""
    return {
        "source_key": "california",
        "status": "ok",
        "items": [
            {"id": f"id-{n}", "text": text, "relevance": "core"}
            for n, (text, _x) in enumerate(items, 1)
        ],
    }


REF_INDEX = {
    "CA1": {"id": "id-1", "text": "Identify electrical hazards."},
    "CA2": {"id": "id-2", "text": "Demonstrate safe handling of tools."},
}


def test_fill_links_existing_row_and_adds_new_row_with_index_ids() -> None:
    rows = [_row("Identify hazards in a shop.", refs=["ADV1"])]
    extract = _ca_extract(
        [("Identify electrical hazards.", ""), ("Demonstrate safe handling of tools.", "")]
    )
    provider = FakeProvider(
        [
            {
                "matches": [{"row": 1, "ref": "CA1"}],
                "new_rows": [
                    {
                        "k12_subject": "Tools",
                        "usmo": "Demonstrate safe handling of tools",
                        "objectives": [],
                        "ref": "CA2",
                    }
                ],
            }
        ]
    )
    notes = fill_missed_sources(
        provider, "Manufacturing", "Maintenance", rows, [extract], REF_INDEX, max_passes=1
    )
    assert rows[0]["ca_id"] == "id-1"
    assert rows[0]["ca_text"] == "Identify electrical hazards."
    assert rows[0]["ca_relationship"] == "requires_review"
    assert "CA1" in rows[0]["refs"]
    new = rows[1]
    assert new["usmo"] == "Demonstrate safe handling of tools."
    assert new["k12_subject"] == "Tools"
    assert new["ca_id"] == "id-2"
    assert new["refs"] == ["CA2"]
    assert any("linked 1 items" in note for note in notes)


def test_fill_rejects_refs_outside_the_call_and_duplicate_usmos() -> None:
    rows = [_row("Identify hazards in a shop.", refs=["ADV1"])]
    extract = _ca_extract([("Identify electrical hazards.", "")])
    provider = FakeProvider(
        [
            {
                "matches": [{"row": 1, "ref": "CA9"}],
                "new_rows": [
                    {
                        "k12_subject": "Safety",
                        "usmo": "Identify hazards in a shop.",
                        "objectives": [],
                        "ref": "CA1",
                    },
                ],
            },
            {"matches": [], "new_rows": []},
        ]
    )
    fill_missed_sources(provider, "", "", rows, [extract], REF_INDEX, max_passes=2)
    assert len(rows) == 1
    assert "ca_id" not in rows[0] or not rows[0].get("ca_id")


def test_fill_keeps_non_assessable_items_out_of_rows() -> None:
    rows = [_row("Identify hazards in a shop.", refs=["ADV1"])]
    extract = _ca_extract([("Students will gain foundational knowledge in this course.", "")])
    provider = FakeProvider([])
    notes = fill_missed_sources(provider, "", "", rows, [extract], {}, max_passes=1)
    assert provider.calls == []
    assert any("held out" in note for note in notes)


def test_fill_reports_failed_call_without_changing_rows() -> None:
    rows = [_row("Identify hazards in a shop.", refs=["ADV1"])]
    extract = _ca_extract([("Identify electrical hazards.", "")])
    provider = FakeProvider([RuntimeError("boom")])
    notes = fill_missed_sources(provider, "", "", rows, [extract], REF_INDEX, max_passes=1)
    assert len(rows) == 1
    assert rows[0].get("ca_id") is None
    assert any("pass failed" in note for note in notes)


def test_fill_skips_when_no_time_left() -> None:
    rows = [_row("Identify hazards in a shop.", refs=["ADV1"])]
    extract = _ca_extract([("Identify electrical hazards.", "")])
    provider = FakeProvider([])
    notes = fill_missed_sources(provider, "", "", rows, [extract], REF_INDEX, seconds_left=5)
    assert provider.calls == []
    assert notes == ["Skipped the missed-source pass: not enough time left."]


def test_repair_applies_a_faithful_rewrite() -> None:
    rows = [
        {
            "k12_subject": "Electrical",
            "usmo": "Students will identify furnace components",
            "ca_id": "id-1",
            "ca_text": "Identify the components of a furnace.",
            "refs": ["CA1"],
        }
    ]
    provider = FakeProvider(
        [{"fixes": [{"row": 1, "usmo": "Identify the components of a furnace", "objectives": []}]}]
    )
    notes = repair_usmo_wording(provider, rows)
    assert rows[0]["usmo"] == "Identify the components of a furnace."
    assert notes == ["Rewrote 1 USMOs that broke the wording rules."]


def test_repair_refuses_a_rewrite_that_lowers_demand() -> None:
    rows = [
        {
            "k12_subject": "Assessment",
            "usmo": "Examine the furnace efficiency",
            "ca_id": "id-1",
            "ca_text": "Assess the efficiency of a furnace.",
            "refs": ["CA1"],
        }
    ]
    provider = FakeProvider(
        [{"fixes": [{"row": 1, "usmo": "Identify the furnace efficiency", "objectives": []}]}]
    )
    notes = repair_usmo_wording(provider, rows)
    assert rows[0]["usmo"] == "Examine the furnace efficiency"
    assert any("still break the wording rules" in note for note in notes)


def test_repair_reports_invalid_reply_as_failed_call() -> None:
    rows = [
        {
            "k12_subject": "Electrical",
            "usmo": "Students will identify furnace components",
            "ca_id": "id-1",
            "ca_text": "Identify the components of a furnace.",
            "refs": ["CA1"],
        }
    ]
    provider = FakeProvider(["not json"])
    notes = repair_usmo_wording(provider, rows)
    assert rows[0]["usmo"] == "Students will identify furnace components"
    assert notes == ["1 USMOs break the wording rules; the rewrite call failed."]


def test_repair_makes_no_call_when_all_usmos_pass() -> None:
    rows = [
        {
            "k12_subject": "Electrical",
            "usmo": "Identify the components of a furnace.",
            "ca_id": "id-1",
            "ca_text": "Identify the components of a furnace.",
            "refs": ["CA1"],
        }
    ]
    provider = FakeProvider([])
    assert repair_usmo_wording(provider, rows) == []
    assert provider.calls == []
