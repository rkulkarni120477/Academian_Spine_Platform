"""MCP update_rows: propose, human approval of the exact change, apply, and the database guard.

Real PostgreSQL on a disposable cluster. Proposals come from the MCP tool. Approval and apply go
through the REST approval routes, as a human would. The approver's direct write is checked against
the database role, not only the application.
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

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.export.national import NATIONAL_FIELDS
from spine_platform.main import create_app
from spine_platform.spines.validation import COURSE_LEVELS, VALID_ASSESSMENT, VALID_BLOOMS

ADMIN = uuid.UUID("60000000-0000-4000-8000-0000000000a1")


@pytest.fixture
def world(api, monkeypatch):  # noqa: F811
    """Draft spine with two rows, an ADMIN in tenant A, and the draft as the current version."""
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
                "VALUES (:id, 'admin@local.invalid', 'Synthetic', CAST('ADMIN' AS user_role), "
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
            "'SECOND-COURSE'" if name == "course_id_national" else name for name in NATIONAL_FIELDS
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


def _row_ids(engine):
    with engine.connect() as c:
        return [
            str(r[0])
            for r in c.execute(
                sa.text("SELECT id FROM spine_rows WHERE spine_version_id = :v ORDER BY row_order"),
                {"v": DRAFT_VERSION},
            )
        ]


def _payload(row_id, course="NEW-COURSE-1", skill="Updated skill"):
    values = {name: f"v-{name}" for name in NATIONAL_FIELDS}
    values["course_level"] = sorted(COURSE_LEVELS)[0]
    values["blooms_level"] = sorted(VALID_BLOOMS)[0]
    values["assessment_method"] = sorted(VALID_ASSESSMENT)[0]
    values["suggested_instr_hours"] = "12"
    values["course_id_national"] = course
    values["national_skill_statement"] = skill
    return {"id": row_id, **values}


def _propose(client, rows, user=CREATOR, tenant=TENANT_A, revision=None, spine=DRAFT_SPINE):
    return _call(
        client,
        user,
        tenant,
        "update_rows",
        {
            "spine_id": str(spine),
            "expected_revision": revision if revision is not None else _revision(client),
            "rows": rows,
        },
    )


def _revision(client):
    return _call(client, CREATOR, TENANT_A, "get_spine", {"spine_id": str(DRAFT_SPINE)})[
        "content_revision"
    ]


def _db_row(engine, row_id):
    with engine.connect() as c:
        return c.execute(
            sa.text(
                "SELECT course_id_national, national_skill_statement FROM spine_rows WHERE id = :id"
            ),
            {"id": row_id},
        ).one()


def _revision_in_db(engine):
    with engine.connect() as c:
        return c.execute(
            sa.text("SELECT content_revision FROM spine_versions WHERE id = :v"),
            {"v": DRAFT_VERSION},
        ).scalar()


def _code(response):
    body = response.json()
    return (body.get("error") or body.get("detail") or {}).get("code")


def _post(client, user, path):
    return client.post(path, headers=headers(user, TENANT_A))


def test_proposal_writes_nothing(world):
    ids = _row_ids(world)
    before = _db_row(world, ids[0]), _revision_in_db(world)
    with TestClient(create_app()) as client:
        proposal = _propose(client, [_payload(ids[0])])
    assert proposal["status"] == "PENDING_APPROVAL"
    assert proposal["change"]["rows"][0]["id"] == ids[0]
    assert (_db_row(world, ids[0]), _revision_in_db(world)) == before


def test_apply_without_approval_is_refused(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        pid = _propose(client, [_payload(ids[0])])["proposal_id"]
        response = _post(client, ADMIN, f"/api/v1/approvals/{pid}/apply")
    assert response.status_code == 409
    assert _code(response) == "NOT_APPROVED"


def test_requester_cannot_approve_their_own_change(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        proposal = _propose(client, [_payload(ids[0])])
        response = client.post(
            f"/api/v1/approvals/{proposal['proposal_id']}/approve",
            headers=headers(CREATOR, TENANT_A),
            json={"change": proposal["change"]},
        )
    assert response.status_code == 403
    assert _code(response) == "SELF_APPROVAL"


def test_admin_approves_the_exact_change_and_apply_writes_it(world):
    ids = _row_ids(world)
    before_rev = _revision_in_db(world)
    with TestClient(create_app()) as client:
        proposal = _propose(client, [_payload(ids[0])])
        pid = proposal["proposal_id"]
        approved = client.post(
            f"/api/v1/approvals/{pid}/approve",
            headers=headers(ADMIN, TENANT_A),
            json={"change": proposal["change"]},
        )
        assert approved.status_code == 200, approved.text
        applied = _post(client, ADMIN, f"/api/v1/approvals/{pid}/apply")
    assert applied.status_code == 200, applied.text
    assert applied.json()["written_count"] == 1
    course, skill = _db_row(world, ids[0])
    assert (course, skill) == ("NEW-COURSE-1", "Updated skill")
    assert _revision_in_db(world) == before_rev + 1
    with world.connect() as c:
        audit = c.execute(
            sa.text(
                "SELECT count(*) FROM audit_events WHERE action = 'MCP_ROWS_UPDATED' "
                "AND entity_id = :v"
            ),
            {"v": str(DRAFT_VERSION)},
        ).scalar()
    assert audit == 1


def test_approval_of_an_altered_change_is_refused(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        proposal = _propose(client, [_payload(ids[0])])
        altered = {**proposal["change"], "rows": [_payload(ids[0], skill="Something else")]}
        response = client.post(
            f"/api/v1/approvals/{proposal['proposal_id']}/approve",
            headers=headers(ADMIN, TENANT_A),
            json={"change": altered},
        )
    assert response.status_code == 409
    assert _code(response) == "APPROVAL_MISMATCH"


def test_revision_change_after_approval_blocks_the_apply(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        proposal = _propose(client, [_payload(ids[0])])
        pid = proposal["proposal_id"]
        client.post(
            f"/api/v1/approvals/{pid}/approve",
            headers=headers(ADMIN, TENANT_A),
            json={"change": proposal["change"]},
        )
        with world.begin() as c:
            c.execute(
                sa.text(
                    "UPDATE spine_versions SET content_revision = content_revision + 1 "
                    "WHERE id = :v"
                ),
                {"v": DRAFT_VERSION},
            )
        response = _post(client, ADMIN, f"/api/v1/approvals/{pid}/apply")
    assert response.status_code == 409
    assert _code(response) == "REVISION_CONFLICT"
    assert _db_row(world, ids[0])[1] != "Updated skill"


def test_a_second_apply_is_refused(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        proposal = _propose(client, [_payload(ids[0])])
        pid = proposal["proposal_id"]
        client.post(
            f"/api/v1/approvals/{pid}/approve",
            headers=headers(ADMIN, TENANT_A),
            json={"change": proposal["change"]},
        )
        assert _post(client, ADMIN, f"/api/v1/approvals/{pid}/apply").status_code == 200
        second = _post(client, ADMIN, f"/api/v1/approvals/{pid}/apply")
    assert second.status_code == 409
    # The first apply already moved the revision, so the revision check refuses before the
    # executed check. Either refusal is safe: nothing is written twice.
    assert _code(second) in {"ALREADY_EXECUTED", "REVISION_CONFLICT"}


def test_viewer_cannot_propose(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        result = _propose(client, [_payload(ids[0])], user=VIEWER)
    assert result["error"] == "FORBIDDEN"


def test_other_tenant_cannot_propose(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        result = _propose(client, [_payload(ids[0])], user=OTHER_CREATOR, tenant=TENANT_B)
    assert result["error"] == "NOT_FOUND"


def test_stale_revision_is_refused_at_proposal(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        result = _propose(client, [_payload(ids[0])], revision=999)
    assert result["error"] == "CONFLICT"


def test_course_id_that_another_row_uses_is_refused(world):
    ids = _row_ids(world)
    with TestClient(create_app()) as client:
        result = _propose(client, [_payload(ids[0], course="SECOND-COURSE")])
    assert result["error"] == "CONFLICT"


def test_row_not_on_the_current_version_is_refused(world):
    with TestClient(create_app()) as client:
        result = _propose(client, [_payload(str(uuid.uuid4()))])
    assert result["error"] == "NOT_FOUND"


def test_incomplete_row_is_refused(world):
    ids = _row_ids(world)
    incomplete = _payload(ids[0])
    del incomplete["blooms_level"]
    with TestClient(create_app()) as client:
        result = _propose(client, [incomplete])
    assert result["error"] == "VALIDATION_FAILED"


def test_approver_role_cannot_write_rows_outside_an_approved_apply(world):
    ids = _row_ids(world)
    engine = runtime(world, "test_human")
    try:
        with pytest.raises(sa.exc.DBAPIError) as raised:
            with (
                TenantSession(engine, scope=TenantContext(TENANT_A, ADMIN)) as session,
                session.begin(),
            ):
                session.execute(
                    sa.text(
                        "UPDATE spine_rows SET national_skill_statement = 'direct' WHERE id = :id"
                    ),
                    {"id": uuid.UUID(ids[0])},
                )
        assert "approved proposal" in str(raised.value)
    finally:
        engine.dispose()
    assert _db_row(world, ids[0])[1] != "direct"
