"""Spine lifecycle transitions (Phase E state changes) through the API, on real PostgreSQL.

The API role performs assignment, submission and change requests. Only the human-approver role
approves and publishes. Synthetic data only.
"""

import uuid

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_tenancy import runtime

from db_sessions import session_token
from spine_platform.export.national import NATIONAL_FIELDS
from spine_platform.main import create_app

SECRET = "s" * 64
TENANT_A = uuid.UUID("90000000-0000-4000-8000-00000000000a")
TENANT_B = uuid.UUID("90000000-0000-4000-8000-00000000000b")
CREATOR = uuid.UUID("91000000-0000-4000-8000-000000000001")
ADMIN = uuid.UUID("91000000-0000-4000-8000-000000000002")
SME = uuid.UUID("91000000-0000-4000-8000-000000000003")
SME_OTHER = uuid.UUID("91000000-0000-4000-8000-000000000004")
VIEWER = uuid.UUID("91000000-0000-4000-8000-000000000005")
OTHER_B = uuid.UUID("91000000-0000-4000-8000-000000000006")
SPINE = uuid.UUID("92000000-0000-4000-8000-000000000001")
VERSION = uuid.UUID("93000000-0000-4000-8000-000000000001")
OTHER_SPINE = uuid.UUID("92000000-0000-4000-8000-0000000000b1")
OTHER_VERSION = uuid.UUID("93000000-0000-4000-8000-0000000000b1")

GOOD_ROW = {
    "course_id_national": "C-1",
    "national_cluster": "Cluster",
    "national_pathway": "Pathway",
    "course_level": "Introductory",
    "competency_domain": "Domain",
    "national_skill_statement": "Skill one",
    "target_credential": "Credential",
    "exam_objective_id": "EO-1",
    "workplace_skill_code": "WS-1",
    "required_tool_category": "Tools",
    "foundation_standard_ref": "FS-1",
    "blooms_level": "Apply",
    "suggested_instr_hours": 12,
    "assessment_method": "Quiz",
}


_OWNER: dict = {}


@pytest.fixture
def world(database, monkeypatch):
    _OWNER["engine"] = database
    with database.begin() as c:
        c.execute(sa.text("SET LOCAL session_replication_role = replica"))
        for tenant, slug in [(TENANT_A, "alpha"), (TENANT_B, "beta")]:
            c.execute(
                sa.text("INSERT INTO tenants (id, slug, name) VALUES (:id, :s, :s)"),
                {"id": tenant, "s": slug},
            )
        people = [
            (CREATOR, TENANT_A, "creator@local.invalid", "CREATOR"),
            (ADMIN, TENANT_A, "admin@local.invalid", "ADMIN"),
            (SME, TENANT_A, "sme@local.invalid", "SME_REVIEWER"),
            (SME_OTHER, TENANT_A, "sme2@local.invalid", "SME_REVIEWER"),
            (VIEWER, TENANT_A, "viewer@local.invalid", "VIEWER"),
            (OTHER_B, TENANT_B, "other@local.invalid", "CREATOR"),
        ]
        for user, tenant, email, role in people:
            c.execute(
                sa.text(
                    "INSERT INTO users (id, email, name, role, cognito_sub, is_active) VALUES "
                    "(:id, :email, 'Synthetic', CAST(:role AS user_role), :sub, true)"
                ),
                {"id": user, "email": email, "role": role, "sub": str(user)},
            )
            c.execute(
                sa.text(
                    "INSERT INTO tenant_memberships (tenant_id, user_id, role, is_active) "
                    "VALUES (:t, :u, :r, true)"
                ),
                {"t": tenant, "u": user, "r": role},
            )
        for spine, version, tenant, owner in [
            (SPINE, VERSION, TENANT_A, CREATOR),
            (OTHER_SPINE, OTHER_VERSION, TENANT_B, OTHER_B),
        ]:
            c.execute(
                sa.text(
                    "INSERT INTO spines (id, tenant_id, name, cluster, cluster_code, pathway, "
                    "pathway_code, created_by) VALUES (:id, :t, 'S', 'c', 'c', 'p', 'p', :owner)"
                ),
                {"id": spine, "t": tenant, "owner": owner},
            )
            c.execute(
                sa.text(
                    "INSERT INTO spine_versions (id, tenant_id, spine_id, version_number, status, "
                    "created_by) VALUES (:id, :t, :spine, 1, 'DRAFT', :owner)"
                ),
                {"id": version, "t": tenant, "spine": spine, "owner": owner},
            )
            c.execute(
                sa.text("UPDATE spines SET current_version_id = :v WHERE id = :id"),
                {"v": version, "id": spine},
            )
        columns = ", ".join(NATIONAL_FIELDS)
        placeholders = ", ".join(f":{name}" for name in NATIONAL_FIELDS)
        c.execute(
            sa.text(
                "INSERT INTO spine_rows (id, tenant_id, spine_version_id, row_order, certificates, "
                f"{columns}) VALUES (:id, :t, :version, 1, '[]', {placeholders})"
            ),
            {"id": uuid.uuid4(), "t": TENANT_A, "version": VERSION, **GOOD_ROW},
        )
    monkeypatch.setenv("SPINE_ENV", "local")
    monkeypatch.setenv("SPINE_LOCAL_AUTH_SECRET", SECRET)
    monkeypatch.setenv(
        "SPINE_LOCAL_DATABASE_URL", runtime(database).url.render_as_string(hide_password=False)
    )
    monkeypatch.setenv(
        "SPINE_HUMAN_DATABASE_URL",
        runtime(database, "test_human").url.render_as_string(hide_password=False),
    )
    monkeypatch.setenv("SPINE_LOCAL_API_HOST", "testserver")
    return database


def auth(user, tenant):
    token = session_token(_OWNER["engine"], user, None)
    return {"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant)}


def url(suffix):
    return f"/api/v1/spines/{SPINE}/versions/{VERSION}{suffix}"


def force_status(database, status):
    """Test setup only: the superuser bypasses triggers to put a version in a given state."""
    with database.begin() as c:
        c.execute(sa.text("SET LOCAL session_replication_role = replica"))
        c.execute(
            sa.text("UPDATE spine_versions SET status = CAST(:s AS spine_status)"), {"s": status}
        )


def status_of(database, version=VERSION):
    with database.connect() as c:
        return c.execute(
            sa.text("SELECT status::text FROM spine_versions WHERE id = :id"), {"id": version}
        ).scalar_one()


def assign(client, sme=SME):
    return client.post(
        url("/assign-sme"), json={"sme_user_id": str(sme)}, headers=auth(CREATOR, TENANT_A)
    )


def test_assign_requires_an_active_sme_in_the_tenant(world):
    client = TestClient(create_app())
    assert assign(client, sme=VIEWER).status_code == 422
    assert assign(client, sme=OTHER_B).status_code == 422
    assert assign(client).status_code == 200
    viewer = client.post(
        url("/assign-sme"), json={"sme_user_id": str(SME)}, headers=auth(VIEWER, TENANT_A)
    )
    assert viewer.status_code == 403


def test_submit_needs_an_assignment_and_passing_validation(world):
    client = TestClient(create_app())
    early = client.post(url("/submit"), headers=auth(CREATOR, TENANT_A))
    assert early.status_code == 409
    assign(client)
    with world.begin() as c:
        # Test seeding only: the schema owner inherits the approver role, so the row guard
        # would refuse this direct edit. Triggers are bypassed for this one statement.
        c.execute(sa.text("SET LOCAL session_replication_role = replica"))
        c.execute(sa.text("UPDATE spine_rows SET blooms_level = 'Nonsense'"))
    bad = client.post(url("/submit"), headers=auth(CREATOR, TENANT_A))
    assert bad.status_code == 409
    assert "validation" in bad.json()["error"]["message"]
    with world.begin() as c:
        # Test seeding only: the schema owner inherits the approver role, so the row guard
        # would refuse this direct edit. Triggers are bypassed for this one statement.
        c.execute(sa.text("SET LOCAL session_replication_role = replica"))
        c.execute(sa.text("UPDATE spine_rows SET blooms_level = 'Apply'"))
    ok = client.post(url("/submit"), headers=auth(CREATOR, TENANT_A))
    assert ok.status_code == 200
    assert status_of(world) == "IN_REVIEW"


def test_only_the_assigned_sme_can_request_changes_or_approve(world):
    client = TestClient(create_app())
    assign(client)
    client.post(url("/submit"), headers=auth(CREATOR, TENANT_A))
    other = client.post(
        url("/request-changes"), json={"comment": "fix it"}, headers=auth(SME_OTHER, TENANT_A)
    )
    assert other.status_code == 403
    other_approve = client.post(url("/approve"), json={}, headers=auth(SME_OTHER, TENANT_A))
    assert other_approve.status_code == 403
    assert status_of(world) == "IN_REVIEW"


def test_request_changes_then_resubmit(world):
    client = TestClient(create_app())
    assign(client)
    client.post(url("/submit"), headers=auth(CREATOR, TENANT_A))
    empty = client.post(
        url("/request-changes"), json={"comment": "  "}, headers=auth(SME, TENANT_A)
    )
    assert empty.status_code == 422
    changed = client.post(
        url("/request-changes"), json={"comment": "tighten skill"}, headers=auth(SME, TENANT_A)
    )
    assert changed.status_code == 200
    assert status_of(world) == "CHANGES_REQUESTED"
    again = client.post(url("/submit"), headers=auth(CREATOR, TENANT_A))
    assert again.status_code == 200
    assert status_of(world) == "IN_REVIEW"


def test_approval_is_recorded_and_freezes_the_version(world):
    client = TestClient(create_app())
    assign(client)
    client.post(url("/submit"), headers=auth(CREATOR, TENANT_A))
    approved = client.post(
        url("/approve"), json={"notes": "looks right"}, headers=auth(SME, TENANT_A)
    )
    assert approved.status_code == 200
    assert status_of(world) == "APPROVED"
    with world.connect() as c:
        record = c.execute(
            sa.text("SELECT approved_by, decision::text FROM approvals WHERE version_id = :v"),
            {"v": VERSION},
        ).one()
        approved_at = c.execute(
            sa.text("SELECT approved_at FROM spine_versions WHERE id = :v"), {"v": VERSION}
        ).scalar()
    assert (record.approved_by, record.decision) == (SME, "APPROVED")
    assert approved_at is not None
    with world.begin() as c:
        with pytest.raises(sa.exc.DBAPIError):
            c.execute(sa.text("UPDATE spine_rows SET national_skill_statement = 'changed'"))


def test_api_role_cannot_move_a_version_to_approved_or_published(world):
    api = runtime(world)
    force_status(world, "IN_REVIEW")
    with api.begin() as c:
        c.execute(sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(TENANT_A)})
        for target in ("APPROVED", "PUBLISHED"):
            with pytest.raises(sa.exc.DBAPIError):
                c.execute(
                    sa.text("UPDATE spine_versions SET status = CAST(:s AS spine_status)"),
                    {"s": target},
                )


def test_illegal_transition_is_refused_even_for_the_human_role(world):
    human = runtime(world, "test_human")
    force_status(world, "DRAFT")
    with human.begin() as c:
        c.execute(sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(TENANT_A)})
        with pytest.raises(sa.exc.DBAPIError):
            c.execute(sa.text("UPDATE spine_versions SET status = 'APPROVED'"))


def test_publish_by_owner_supersedes_the_earlier_publication(world):
    client = TestClient(create_app())
    earlier = uuid.UUID("93000000-0000-4000-8000-0000000000e1")
    with world.begin() as c:
        c.execute(
            sa.text(
                "INSERT INTO spine_versions (id, tenant_id, spine_id, version_number, status, "
                "created_by) VALUES (:id, :t, :s, 0, 'PUBLISHED', :u)"
            ),
            {"id": earlier, "t": TENANT_A, "s": SPINE, "u": CREATOR},
        )
    assign(client)
    client.post(url("/submit"), headers=auth(CREATOR, TENANT_A))
    client.post(url("/approve"), json={}, headers=auth(SME, TENANT_A))
    sme_publish = client.post(url("/publish"), headers=auth(SME, TENANT_A))
    assert sme_publish.status_code == 403
    published = client.post(url("/publish"), headers=auth(CREATOR, TENANT_A))
    assert published.status_code == 200
    assert status_of(world) == "PUBLISHED"
    assert status_of(world, earlier) == "APPROVED"
    with world.connect() as c:
        current = c.execute(
            sa.text("SELECT current_version_id, status::text FROM spines WHERE id = :id"),
            {"id": SPINE},
        ).one()
        records = c.execute(
            sa.text("SELECT count(*) FROM publication_records WHERE version_id = :v"),
            {"v": VERSION},
        ).scalar()
    assert (current.current_version_id, current.status) == (VERSION, "PUBLISHED")
    assert records == 1


def test_publish_requires_an_approved_version(world):
    client = TestClient(create_app())
    response = client.post(url("/publish"), headers=auth(CREATOR, TENANT_A))
    assert response.status_code == 409


def test_other_tenant_cannot_act_on_the_spine(world):
    client = TestClient(create_app())
    assert (
        client.post(
            url("/assign-sme"), json={"sme_user_id": str(SME)}, headers=auth(OTHER_B, TENANT_B)
        ).status_code
        == 404
    )
    assert client.post(url("/submit"), headers=auth(OTHER_B, TENANT_B)).status_code == 404


def test_human_actions_fail_closed_without_a_human_engine(world, monkeypatch):
    monkeypatch.delenv("SPINE_HUMAN_DATABASE_URL", raising=False)
    client = TestClient(create_app())
    response = client.post(url("/approve"), json={}, headers=auth(SME, TENANT_A))
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "HUMAN_ROLE_NOT_CONFIGURED"


def test_each_transition_is_audited(world):
    client = TestClient(create_app())
    assign(client)
    client.post(url("/submit"), headers=auth(CREATOR, TENANT_A))
    client.post(url("/approve"), json={}, headers=auth(SME, TENANT_A))
    with world.connect() as c:
        actions = [
            row[0]
            for row in c.execute(
                sa.text(
                    "SELECT action FROM audit_events WHERE entity_id = :v "
                    "ORDER BY created_at, action"
                ),
                {"v": str(VERSION)},
            )
        ]
    assert sorted(actions) == sorted(["approve", "assign_sme", "submit_for_review"])
