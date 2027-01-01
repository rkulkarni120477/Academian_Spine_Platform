"""MCP unpack cursors: open, read batches, progress, abort, owner-only access and the commit gate.

Real PostgreSQL on a disposable cluster. Cursors are opened through the same MCP path as the other
tools. The one row on the draft version is the fixture's row, so batch sizes here are 1.
"""

import uuid

import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_mcp_reads import _call
from test_spine_core_api import (  # noqa: F401 - api is a fixture
    CREATOR,
    DRAFT_SPINE,
    DRAFT_VERSION,
    OTHER_CREATOR,
    PUBLISHED_SPINE,
    TENANT_A,
    TENANT_B,
    VIEWER,
    api,
)
from test_mcp_reads import current_versions  # noqa: F401 - fixture

from spine_platform.main import create_app

SECOND_ADMIN = uuid.UUID("60000000-0000-4000-8000-000000000005")


def _add_second_admin(engine):
    with engine.begin() as c:
        c.execute(
            sa.text(
                "INSERT INTO users (id, email, name, role, cognito_sub, is_active) "
                "VALUES (:id, 'second@local.invalid', 'Synthetic', CAST('ADMIN' AS user_role), "
                ":sub, true)"
            ),
            {"id": SECOND_ADMIN, "sub": str(SECOND_ADMIN)},
        )
        c.execute(
            sa.text(
                "INSERT INTO tenant_memberships (tenant_id, user_id, role, is_active) "
                "VALUES (:t, :u, 'ADMIN', true)"
            ),
            {"t": TENANT_A, "u": SECOND_ADMIN},
        )


def _start(client, user=CREATOR, tenant=TENANT_A, spine=DRAFT_SPINE, subject=None):
    args = {"spine_id": str(spine)}
    if subject is not None:
        args["subject"] = subject
    return _call(client, user, tenant, "start_unpack_session", args)


def test_creator_opens_a_cursor_and_reads_the_batch(current_versions):  # noqa: F811
    with TestClient(create_app()) as client:
        opened = _start(client)
        assert opened["status"] == "open"
        assert opened["source_row_count"] == 1
        assert opened["remaining_source_rows"] == 1
        batch = _call(
            client, CREATOR, TENANT_A, "get_next_batch", {"session_id": opened["session_id"]}
        )
    assert batch["batch_size"] == 1
    assert batch["batch_index"] == 1
    assert batch["rows"][0]["competency_domain"] == "v-competency_domain"


def test_same_request_returns_the_open_cursor_and_the_same_batch(current_versions):  # noqa: F811
    with TestClient(create_app()) as client:
        first = _start(client)
        again = _start(client)
        batch_a = _call(
            client, CREATOR, TENANT_A, "get_next_batch", {"session_id": first["session_id"]}
        )
        batch_b = _call(
            client, CREATOR, TENANT_A, "get_next_batch", {"session_id": first["session_id"]}
        )
    assert again["session_id"] == first["session_id"]
    assert batch_a["batch_id"] == batch_b["batch_id"]  # not committed, so it does not advance


def test_second_user_cannot_open_a_cursor_on_the_same_spine(current_versions):  # noqa: F811
    _add_second_admin(current_versions)
    with TestClient(create_app()) as client:
        _start(client)
        blocked = _start(client, user=SECOND_ADMIN)
    assert blocked["error"] == "SESSION_OPEN"


def test_another_user_cannot_read_or_abort_someone_elses_cursor(current_versions):  # noqa: F811
    _add_second_admin(current_versions)
    with TestClient(create_app()) as client:
        opened = _start(client)
        sid = opened["session_id"]
        read = _call(client, SECOND_ADMIN, TENANT_A, "get_session_progress", {"session_id": sid})
        abort = _call(client, SECOND_ADMIN, TENANT_A, "abort_session", {"session_id": sid})
        still_open = _call(client, CREATOR, TENANT_A, "get_session_progress", {"session_id": sid})
    assert read["error"] == "NOT_FOUND"
    assert abort["error"] == "NOT_FOUND"
    assert still_open["status"] == "open"


def test_other_tenant_cannot_open_or_read_a_cursor(current_versions):  # noqa: F811
    with TestClient(create_app()) as client:
        opened = _start(client)
        denied = _start(client, user=OTHER_CREATOR, tenant=TENANT_B)
        read = _call(
            client,
            OTHER_CREATOR,
            TENANT_B,
            "get_session_progress",
            {"session_id": opened["session_id"]},
        )
    assert denied["error"] == "NOT_FOUND"  # tenant B has no such spine
    assert read["error"] == "NOT_FOUND"


def test_viewer_cannot_open_a_cursor(current_versions):  # noqa: F811
    with TestClient(create_app()) as client:
        result = _start(client, user=VIEWER)
    assert result["error"] == "FORBIDDEN"


def test_cursor_on_a_published_version_is_refused(current_versions):  # noqa: F811
    with TestClient(create_app()) as client:
        result = _start(client, spine=PUBLISHED_SPINE)
    assert result["error"] == "NOT_PATCHABLE"


def test_subject_cursor_and_unknown_subject(current_versions):  # noqa: F811
    with TestClient(create_app()) as client:
        unknown = _start(client, subject="no such subject")
        known = _start(client, subject="  V-COMPETENCY_DOMAIN ")
    assert unknown["error"] == "SUBJECT_NOT_FOUND"
    assert known["status"] == "open"
    assert known["subject"] == "v-competency_domain"
    assert known["source_row_count"] == 1


def test_abort_stops_the_cursor_and_hides_the_batch(current_versions):  # noqa: F811
    with TestClient(create_app()) as client:
        sid = _start(client)["session_id"]
        aborted = _call(client, CREATOR, TENANT_A, "abort_session", {"session_id": sid})
        batch = _call(client, CREATOR, TENANT_A, "get_next_batch", {"session_id": sid})
        reopened = _start(client)
    assert aborted["status"] == "aborted"
    assert batch["status"] == "aborted"
    assert batch["batch_id"] is None
    assert reopened["session_id"] != sid  # a new cursor can open after an abort


def test_commit_batch_is_refused_and_changes_nothing(current_versions):  # noqa: F811
    engine = current_versions
    with TestClient(create_app()) as client:
        sid = _start(client)["session_id"]
        batch = _call(client, CREATOR, TENANT_A, "get_next_batch", {"session_id": sid})
        result = _call(
            client,
            CREATOR,
            TENANT_A,
            "commit_batch",
            {"session_id": sid, "batch_id": batch["batch_id"], "rows": []},
        )
    assert result["error"] == "NOT_AVAILABLE"
    with engine.connect() as c:
        rows = c.execute(
            sa.text("SELECT count(*) FROM spine_rows WHERE spine_version_id = :v"),
            {"v": DRAFT_VERSION},
        ).scalar()
    assert rows == 1
