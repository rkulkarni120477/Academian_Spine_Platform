"""Credential objective parsers: pure text in, objectives out. Ported behaviour from the reference."""

from __future__ import annotations

from app.services.credentials.parsers import (
    _same_objective_copy,
    merge_certificate_items,
    numbered_outline_items,
    task_enabler_items,
)

OUTLINE = """
1. Project Management Fundamentals
1.1 Identify the project objectives and scope for the team
1.1.1 Confirm stakeholders understand the
goals (approved)
2. Planning
2.1 Create the schedule
Page 4 All rights reserved
"""

TASKS = """
Domain 1 - 42%
Task 1 Plan the project scope.
\u2022 Define deliverables.
\u2022 Confirm acceptance criteria.
Task 2 Manage the schedule.
\u2022 Track milestones.
"""


def test_numbered_outline_copies_printed_numbers_and_groups() -> None:
    items = numbered_outline_items(OUTLINE, "https://example.org/outline")
    ids = [item["id"] for item in items]
    assert ids == ["1.1", "1.1.1", "2.1"]
    assert items[0]["group"] == "1. Project Management Fundamentals"
    assert items[1]["text"] == "Confirm stakeholders understand the goals (approved)"
    assert all(item["uri"] == "https://example.org/outline" for item in items)


def test_section_titles_and_page_furniture_are_not_objectives() -> None:
    items = numbered_outline_items(OUTLINE)
    assert all(item["text"] != "Planning" for item in items)
    assert all("All rights reserved" not in item["text"] for item in items)


def test_task_enablers_are_numbered_under_their_task_and_domain() -> None:
    items = task_enabler_items(TASKS)
    assert [(i["id"], i["text"], i["group"]) for i in items] == [
        ("1.1", "Define deliverables.", "Domain 1"),
        ("1.2", "Confirm acceptance criteria.", "Domain 1"),
        ("2.1", "Track milestones.", "Domain 1"),
    ]


def test_same_objective_copy_collapses_and_keeps_longer_cut_off_copy() -> None:
    raw = [
        {"id": "1.1", "text": "Identify the goals and", "group": "G", "uri": "u1"},
        {"id": "1.1", "text": "Identify the goals and scope.", "group": "G", "uri": "u2"},
        {"id": "1.1", "text": "Identify the goals and scope.", "group": "G", "uri": "u3"},
    ]
    merged = merge_certificate_items(raw)
    assert merged == [
        {"id": "1.1", "text": "Identify the goals and scope.", "group": "G", "uri": "u2"}
    ]


def test_same_number_in_another_domain_is_a_different_objective() -> None:
    raw = [
        {"id": "1.1", "text": "Plan scope.", "group": "Domain 1", "uri": ""},
        {"id": "1.1", "text": "Plan scope.", "group": "Domain 2", "uri": ""},
    ]
    assert len(merge_certificate_items(raw)) == 2


def test_finished_sentence_is_not_a_cut_off_copy() -> None:
    assert _same_objective_copy("plan the work.", "plan the work and more.") is False
    assert _same_objective_copy("plan the", "plan the work.") is True
