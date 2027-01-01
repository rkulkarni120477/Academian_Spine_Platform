"""MCP replace_selected_rows and commit_batch: propose, human approval of the exact plan, apply.

Real PostgreSQL on a disposable cluster. Proposals come from the MCP tools. Approval and apply go
through the REST approval routes, as a human would. Direct writes by the approver role are checked
against the database role.
"""

# ruff: noqa: F811 - pytest fixtures are reused by name from the update-rows module.
import uuid

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_mcp_reads import _call
from test_mcp_update_rows import (  # noqa: F401 - world is a fixture
    ADMIN,
    _db_row,
    _payload,
    _post,
    _revision,
    _revision_in_db,
    _row_ids,
    world,
)
from test_spine_core_api import (  # noqa: F401 - api is a fixture
    CREATOR,
    DRAFT_SPINE,
    DRAFT_VERSION,
    OTHER_CREATOR,
    TENANT_A,
    TENANT_B,
    VIEWER,
    api,
    headers,
)
from test_tenancy import runtime

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.export.national import NATIONAL_FIELDS
from spine_platform.main import create_app


def _new_row(course=None):
    """A payload row without an id: the server adds it with a fresh course ID."""
    row = {name: f"new-{name}" for name in NATIONAL_FIELDS}
    row["course_level"] = _payload("x")["course_level"]
    row["blooms_level"] = _payload("x")["blooms_level"]
    row["assessment_method"] = _payload("x")["assessment_method"]
    row["suggested_instr_hours"] = "5"
    row["course_id_national"] = course or "IGNORED-FOR-NEW"
    return row


def _replace(client, source, rows, user=CREATOR, tenant=TENANT_A, revision=None):
    return _call(
        client,
        user,
        tenant,
        "replace_selected_rows",
        {
            "spine_id": str(DRAFT_SPINE),
            "expected_revision": revision if revision is not None else _revision(client),
            "source_row_ids": [str(value) for value in source],
            "rows": rows,
        },
    )


def _approve_and_apply(client, proposal):
    approved = client.post(
        f"/api/v1/approvals/{proposal['proposal_id']}/approve",
        headers=headers(ADMIN, TENANT_A),
        json={"change": proposal["change"]},
    )
    assert approved.status_code == 200, approved.text
    return _post(client, ADMIN, f"/api/v1/approvals/{proposal['proposal_id']}/apply")


def _db_order(engine):
    with engine.connect() as c:
        return [
            (str(r[0]), r[1])
            for r in c.execute(
                sa.text(
                    "SELECT id, course_id_national FROM spine_rows WHERE spine_version_id = :v "
                    "ORDER BY row_order"
                ),
                {"v": DRAFT_VERSION},
            )
        ]


def _audit_actions(engine):
    with engine.connect() as c:
        return [
            r[0]
            for r in c.execute(
                sa.text("SELECT action FROM audit_events WHERE entity_id = :v"),
                {"v": str(DRAFT_VERSION)},
            )
        ]


def test_replace_proposal_writes_nothing_and_plans_the_span(world):
    ids = _row_ids(world)
    before = (_revision_in_db(world), _db_order(world))
    with TestClient(create_app()) as client:
        proposal = _replace(client, [ids[0]], [_payload(ids[0]), _new_row()])
    assert proposal["status"] == "PENDING_APPROVAL"
    change = proposal["change"]
    assert change["operation"] == "replace_rows"
    assert len(change["new_row_ids"]) == 1
    assert change["final_order"] == [ids[0], change["new_row_ids"][0], ids[1]]
    assert change["row_ids"] == []
    assert (_revision_in_db(world), _db_order(world)) == before


def test_apply_without_approval_is_refused(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        pid = _replace(client, [ids[0]], [_payload(ids[0]), _new_row()])["proposal_id"]
        response = _post(client, ADMIN, f"/api/v1/approvals/{pid}/apply")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NOT_APPROVED"


def test_requester_cannot_approve_their_own_replace(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        proposal = _replace(client, [ids[0]], [_payload(ids[0])])
        response = client.post(
            f"/api/v1/approvals/{proposal['proposal_id']}/approve",
            headers=headers(CREATOR, TENANT_A),
            json={"change": proposal["change"]},
        )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "SELF_APPROVAL"


def test_approved_replace_writes_the_plan_and_bumps_revision_once(world):
    ids = _row_ids(world)
    revision = _revision_in_db(world)
    with TestClient(create_app()) as client:
        proposal = _replace(client, [ids[0]], [_payload(ids[0], course="REPLACED-1"), _new_row()])
        response = _approve_and_apply(client, proposal)
    assert response.status_code == 200, response.text
    new_id = proposal["change"]["new_row_ids"][0]
    order = _db_order(world)
    assert [row_id for row_id, _ in order] == [ids[0], new_id, ids[1]]
    assert order[0][1] == "REPLACED-1"
    assert order[1][1] not in {"REPLACED-1", "SECOND-COURSE"}
    assert _revision_in_db(world) == revision + 1
    assert "MCP_ROWS_REPLACED" in _audit_actions(world)


def test_source_rows_left_out_of_the_payload_are_deleted(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        proposal = _replace(client, ids, [_new_row()])
        assert sorted(proposal["change"]["row_ids"]) == sorted(ids)
        response = _approve_and_apply(client, proposal)
    assert response.status_code == 200, response.text
    order = _db_order(world)
    assert len(order) == 1
    assert order[0][0] == proposal["change"]["new_row_ids"][0]


def test_replace_refuses_a_stale_revision(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        result = _replace(client, [ids[0]], [_payload(ids[0])], revision=999)
    assert result["error"] == "CONFLICT"


def test_replace_refuses_viewer_and_other_tenant(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        viewer = _replace(client, [ids[0]], [_payload(ids[0])], user=VIEWER)
        other = _replace(client, [ids[0]], [_payload(ids[0])], user=OTHER_CREATOR, tenant=TENANT_B)
    assert viewer["error"] == "FORBIDDEN"
    assert other["error"] == "NOT_FOUND"


def test_payload_row_outside_the_selection_is_refused(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        result = _replace(client, [ids[0]], [_payload(ids[1])])
    assert result["error"] == "ROW_NOT_IN_BATCH"


def test_source_row_that_is_not_on_the_version_is_refused(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        result = _replace(client, [str(uuid.uuid4())], [_new_row()])
    assert result["error"] == "VERSION_CONFLICT"
    assert ids


def test_replace_is_refused_while_an_unpack_session_is_open(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        started = _call(
            client, CREATOR, TENANT_A, "start_unpack_session", {"spine_id": str(DRAFT_SPINE)}
        )
        blocked = _replace(client, [ids[0]], [_payload(ids[0])])
        _call(
            client,
            CREATOR,
            TENANT_A,
            "abort_session",
            {"session_id": started["session_id"]},
        )
    assert blocked["error"] == "SESSION_OPEN"


def test_approver_role_cannot_insert_rows_outside_an_approved_apply(world):
    engine = runtime(world, "test_human")
    try:
        with pytest.raises(sa.exc.DBAPIError) as raised:
            with (
                TenantSession(engine, scope=TenantContext(TENANT_A, ADMIN)) as session,
                session.begin(),
            ):
                session.execute(
                    sa.text(
                        "INSERT INTO spine_rows (id, tenant_id, spine_version_id, row_order, "
                        + ", ".join(NATIONAL_FIELDS)
                        + ") SELECT gen_random_uuid(), tenant_id, spine_version_id, 99, "
                        + ", ".join(NATIONAL_FIELDS)
                        + " FROM spine_rows WHERE spine_version_id = :v LIMIT 1"
                    ),
                    {"v": DRAFT_VERSION},
                )
        assert "approved proposal" in str(raised.value)
    finally:
        engine.dispose()


def _start_and_batch(client, subject=None):
    started = _call(
        client,
        CREATOR,
        TENANT_A,
        "start_unpack_session",
        {"spine_id": str(DRAFT_SPINE), "subject": subject},
    )
    batch = _call(
        client, CREATOR, TENANT_A, "get_next_batch", {"session_id": started["session_id"]}
    )
    return started, batch


def _commit(client, session_id, batch_id, rows):
    return _call(
        client,
        CREATOR,
        TENANT_A,
        "commit_batch",
        {"session_id": session_id, "batch_id": batch_id, "rows": rows},
    )


def test_commit_batch_applies_after_approval_and_advances_the_cursor(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        started, batch = _start_and_batch(client)
        proposal = _commit(
            client,
            started["session_id"],
            batch["batch_id"],
            [_payload(ids[0], course="BATCH-1"), _payload(ids[1], course="BATCH-2")],
        )
        assert proposal["status"] == "PENDING_APPROVAL"
        assert proposal["operation"] == "commit_batch"
        assert _db_row(world, ids[0])[0] != "BATCH-1"
        response = _approve_and_apply(client, proposal)
        progress = _call(
            client, CREATOR, TENANT_A, "get_session_progress", {"session_id": started["session_id"]}
        )
    assert response.status_code == 200, response.text
    assert _db_row(world, ids[0])[0] == "BATCH-1"
    assert _db_row(world, ids[1])[0] == "BATCH-2"
    assert progress["status"] == "completed"
    assert progress["remaining_source_rows"] == 0
    assert "MCP_BATCH_COMMITTED" in _audit_actions(world)


def test_commit_batch_refuses_a_batch_that_is_not_the_open_one(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        started, _ = _start_and_batch(client)
        result = _commit(client, started["session_id"], str(uuid.uuid4()), [_payload(ids[0])])
        _call(client, CREATOR, TENANT_A, "abort_session", {"session_id": started["session_id"]})
    assert result["error"] == "BATCH_ALREADY_COMMITTED"


def test_commit_batch_refuses_a_row_of_another_subject(world):
    ids = _row_ids(world)
    with _db_session(world) as c:
        domain = c.execute(
            sa.text("SELECT competency_domain FROM spine_rows WHERE id = :id"),
            {"id": uuid.UUID(ids[0])},
        ).scalar()
    with TestClient(create_app()) as client:
        started, batch = _start_and_batch(client, subject=domain)
        wrong = _payload(ids[0])
        wrong["competency_domain"] = "Another subject entirely"
        result = _commit(client, started["session_id"], batch["batch_id"], [wrong])
        _call(client, CREATOR, TENANT_A, "abort_session", {"session_id": started["session_id"]})
    assert result["error"] == "SUBJECT_MISMATCH"


def _db_session(engine):
    return engine.connect()


def test_approver_role_cannot_move_an_unpack_cursor_outside_an_approved_apply(world):
    with TestClient(create_app()) as client:
        started = _call(
            client, CREATOR, TENANT_A, "start_unpack_session", {"spine_id": str(DRAFT_SPINE)}
        )
        engine = runtime(world, "test_human")
        try:
            with pytest.raises(sa.exc.DBAPIError) as raised:
                with (
                    TenantSession(engine, scope=TenantContext(TENANT_A, ADMIN)) as session,
                    session.begin(),
                ):
                    session.execute(
                        sa.text("UPDATE tenant_unpack_sessions SET next_index = 1 WHERE id = :id"),
                        {"id": uuid.UUID(started["session_id"])},
                    )
            assert "approved proposal" in str(raised.value)
        finally:
            engine.dispose()
        _call(client, CREATOR, TENANT_A, "abort_session", {"session_id": started["session_id"]})
