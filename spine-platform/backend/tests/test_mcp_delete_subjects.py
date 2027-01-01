"""MCP delete_subjects: propose, human approval of the exact change, delete and renumber, guard.

Real PostgreSQL on a disposable cluster. Proposals come from the MCP tool. Approval and apply go
through the REST approval routes. Two subjects exist on the draft, so deleting one leaves the other.
"""

import uuid

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_mcp_reads import _call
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

from spine_platform.export.national import NATIONAL_FIELDS
from spine_platform.main import create_app

ADMIN = uuid.UUID("60000000-0000-4000-8000-0000000000b1")
KEPT_SUBJECT = "v-competency_domain"
DROPPED_SUBJECT = "Second subject"


@pytest.fixture
def world(api, monkeypatch):  # noqa: F811
    """Draft spine with a row in each of two subjects, an ADMIN, and the draft as current."""
    monkeypatch.setenv(
        "SPINE_HUMAN_DATABASE_URL",
        runtime(api, "test_human").url.render_as_string(hide_password=False),
    )
    with api.begin() as c:
        # Test seed only: the schema owner inherits the approver role, whose insert guard
        # would refuse this fixture. Same bypass as test_spine_transitions.
        c.execute(sa.text("SET LOCAL session_replication_role = replica"))
        c.execute(
            sa.text("UPDATE spines SET current_version_id = :v WHERE id = :s"),
            {"v": DRAFT_VERSION, "s": DRAFT_SPINE},
        )
        c.execute(
            sa.text(
                "INSERT INTO users (id, email, name, role, cognito_sub, is_active) "
                "VALUES (:id, 'admin2@local.invalid', 'Synthetic', CAST('ADMIN' AS user_role), "
                ":sub, true)"
            ),
            {"id": ADMIN, "sub": str(ADMIN)},
        )
        c.execute(
            sa.text(
                "INSERT INTO tenant_memberships (tenant_id, user_id, role, is_active) "
                "VALUES (:t, :u, 'ADMIN', true)"
            ),
            {"t": TENANT_A, "u": ADMIN},
        )
        select_list = ", ".join(
            f"'{DROPPED_SUBJECT}'"
            if name == "competency_domain"
            else "'SECOND-COURSE'"
            if name == "course_id_national"
            else name
            for name in NATIONAL_FIELDS
        )
        c.execute(
            sa.text(
                "INSERT INTO spine_rows (id, tenant_id, spine_version_id, row_order, certificates, "
                + ", ".join(NATIONAL_FIELDS)
                + ") SELECT gen_random_uuid(), tenant_id, spine_version_id, row_order + 1, '[]', "
                + select_list
                + " FROM spine_rows WHERE spine_version_id = :v"
            ),
            {"v": DRAFT_VERSION},
        )
    return api


def _rows(engine):
    with engine.connect() as c:
        return [
            (str(r[0]), r[1], r[2])
            for r in c.execute(
                sa.text(
                    "SELECT id, competency_domain, row_order FROM spine_rows "
                    "WHERE spine_version_id = :v ORDER BY row_order"
                ),
                {"v": DRAFT_VERSION},
            )
        ]


def _revision_in_db(engine):
    with engine.connect() as c:
        return c.execute(
            sa.text("SELECT content_revision FROM spine_versions WHERE id = :v"),
            {"v": DRAFT_VERSION},
        ).scalar()


def _code(response):
    body = response.json()
    return (body.get("error") or body.get("detail") or {}).get("code")


def _revision(client):
    return _call(client, CREATOR, TENANT_A, "get_spine", {"spine_id": str(DRAFT_SPINE)})[
        "content_revision"
    ]


def _propose(client, subjects, user=CREATOR, tenant=TENANT_A, revision=None):
    return _call(
        client,
        user,
        tenant,
        "delete_subjects",
        {
            "spine_id": str(DRAFT_SPINE),
            "expected_revision": revision if revision is not None else _revision(client),
            "subjects": subjects,
        },
    )


def _approve(client, proposal, change=None):
    return client.post(
        f"/api/v1/approvals/{proposal['proposal_id']}/approve",
        headers=headers(ADMIN, TENANT_A),
        json={"change": change if change is not None else proposal["change"]},
    )


def test_proposal_writes_nothing(world):
    before = _rows(world), _revision_in_db(world)
    with TestClient(create_app()) as client:
        proposal = _propose(client, [DROPPED_SUBJECT])
    assert proposal["status"] == "PENDING_APPROVAL"
    assert proposal["row_count"] == 1
    assert proposal["change"]["subjects"] == [DROPPED_SUBJECT]
    assert (_rows(world), _revision_in_db(world)) == before


def test_unknown_subject_and_empty_request_are_refused(world):
    with TestClient(create_app()) as client:
        unknown = _propose(client, ["no such subject"])
        empty = _propose(client, ["   "])
    assert unknown["error"] == "SUBJECT_NOT_FOUND"
    assert empty["error"] == "SUBJECTS_REQUIRED"


def test_viewer_and_other_tenant_cannot_propose(world):
    with TestClient(create_app()) as client:
        viewer = _propose(client, [DROPPED_SUBJECT], user=VIEWER)
        other = _propose(client, [DROPPED_SUBJECT], user=OTHER_CREATOR, tenant=TENANT_B)
    assert viewer["error"] == "FORBIDDEN"
    assert other["error"] == "NOT_FOUND"


def test_stale_revision_is_refused(world):
    with TestClient(create_app()) as client:
        result = _propose(client, [DROPPED_SUBJECT], revision=999)
    assert result["error"] == "CONFLICT"


def test_apply_without_approval_is_refused(world):
    with TestClient(create_app()) as client:
        pid = _propose(client, [DROPPED_SUBJECT])["proposal_id"]
        response = client.post(f"/api/v1/approvals/{pid}/apply", headers=headers(ADMIN, TENANT_A))
    assert response.status_code == 409
    assert _code(response) == "NOT_APPROVED"


def test_requester_cannot_approve_their_own_delete(world):
    with TestClient(create_app()) as client:
        proposal = _propose(client, [DROPPED_SUBJECT])
        response = client.post(
            f"/api/v1/approvals/{proposal['proposal_id']}/approve",
            headers=headers(CREATOR, TENANT_A),
            json={"change": proposal["change"]},
        )
    assert response.status_code == 403
    assert _code(response) == "SELF_APPROVAL"


def test_altered_delete_is_not_approvable(world):
    with TestClient(create_app()) as client:
        proposal = _propose(client, [DROPPED_SUBJECT])
        altered = {**proposal["change"], "row_ids": []}
        response = _approve(client, proposal, change=altered)
    assert response.status_code == 409
    assert _code(response) == "APPROVAL_MISMATCH"


def test_approved_delete_removes_the_subject_and_renumbers_the_rest(world):
    before_rev = _revision_in_db(world)
    with TestClient(create_app()) as client:
        proposal = _propose(client, [DROPPED_SUBJECT])
        assert _approve(client, proposal).status_code == 200
        applied = client.post(
            f"/api/v1/approvals/{proposal['proposal_id']}/apply", headers=headers(ADMIN, TENANT_A)
        )
    assert applied.status_code == 200, applied.text
    assert applied.json()["written_count"] == 1
    remaining = _rows(world)
    assert [(subject, order) for _, subject, order in remaining] == [(KEPT_SUBJECT, 1)]
    assert _revision_in_db(world) == before_rev + 1
    with world.connect() as c:
        audit = c.execute(
            sa.text(
                "SELECT count(*) FROM audit_events WHERE action = 'MCP_SUBJECTS_DELETED' "
                "AND entity_id = :v"
            ),
            {"v": str(DRAFT_VERSION)},
        ).scalar()
    assert audit == 1


def test_a_second_apply_of_the_delete_is_refused(world):
    with TestClient(create_app()) as client:
        proposal = _propose(client, [DROPPED_SUBJECT])
        pid = proposal["proposal_id"]
        _approve(client, proposal)
        first = client.post(f"/api/v1/approvals/{pid}/apply", headers=headers(ADMIN, TENANT_A))
        second = client.post(f"/api/v1/approvals/{pid}/apply", headers=headers(ADMIN, TENANT_A))
    assert first.status_code == 200
    assert second.status_code == 409
    assert _code(second) in {"ALREADY_EXECUTED", "REVISION_CONFLICT"}
    assert len(_rows(world)) == 1


def test_approver_role_cannot_delete_rows_outside_an_approved_apply(world):
    ids = _rows(world)
    engine = runtime(world, "test_human")
    try:
        with pytest.raises(sa.exc.DBAPIError) as raised:
            with engine.begin() as c:
                c.execute(
                    sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(TENANT_A)}
                )
                c.execute(
                    sa.text("DELETE FROM spine_rows WHERE id = :id"), {"id": uuid.UUID(ids[1][0])}
                )
        assert "approved proposal" in str(raised.value)
    finally:
        engine.dispose()
    assert len(_rows(world)) == 2
