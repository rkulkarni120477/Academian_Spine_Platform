"""Spine core API (route port slice 3): create, list, get, versions and rows.

Real PostgreSQL on a disposable cluster with synthetic data. Tokens are issued with the local
signing key, so each request goes through the same verification and tenant binding as production.
"""

import uuid

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_tenancy import runtime

from spine_platform.auth.local import issue_token
from spine_platform.export.national import NATIONAL_FIELDS, NATIONAL_HEADER
from spine_platform.main import create_app

SECRET = "s" * 64
TENANT_A = uuid.UUID("50000000-0000-4000-8000-00000000000a")
TENANT_B = uuid.UUID("50000000-0000-4000-8000-00000000000b")
CREATOR = uuid.UUID("60000000-0000-4000-8000-000000000001")
VIEWER = uuid.UUID("60000000-0000-4000-8000-000000000002")
SME = uuid.UUID("60000000-0000-4000-8000-000000000003")
OTHER_CREATOR = uuid.UUID("60000000-0000-4000-8000-000000000004")
DRAFT_SPINE = uuid.UUID("70000000-0000-4000-8000-000000000001")
DRAFT_VERSION = uuid.UUID("71000000-0000-4000-8000-000000000001")
PUBLISHED_SPINE = uuid.UUID("70000000-0000-4000-8000-000000000002")
PUBLISHED_VERSION = uuid.UUID("71000000-0000-4000-8000-000000000002")
OTHER_SPINE = uuid.UUID("70000000-0000-4000-8000-0000000000b1")
OTHER_VERSION = uuid.UUID("71000000-0000-4000-8000-0000000000b1")

ROW_VALUES = {name: f"v-{name}" for name in NATIONAL_FIELDS}
ROW_VALUES["suggested_instr_hours"] = 12


@pytest.fixture
def api(database, monkeypatch):
    with database.begin() as c:
        c.execute(sa.text("SET LOCAL session_replication_role = replica"))
        for tenant, slug in [(TENANT_A, "alpha"), (TENANT_B, "beta")]:
            c.execute(
                sa.text("INSERT INTO tenants (id, slug, name) VALUES (:id, :slug, :slug)"),
                {"id": tenant, "slug": slug},
            )
        for user, email, role, tenant in [
            (CREATOR, "creator@local.invalid", "CREATOR", TENANT_A),
            (VIEWER, "viewer@local.invalid", "VIEWER", TENANT_A),
            (SME, "sme@local.invalid", "SME_REVIEWER", TENANT_A),
            (OTHER_CREATOR, "other@local.invalid", "CREATOR", TENANT_B),
        ]:
            c.execute(
                sa.text(
                    "INSERT INTO users (id, email, name, role, cognito_sub, is_active) "
                    "VALUES (:id, :email, 'Synthetic', CAST(:role AS user_role), :sub, true)"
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
        spines = [
            (DRAFT_SPINE, DRAFT_VERSION, TENANT_A, "Draft spine", "DRAFT", CREATOR),
            (PUBLISHED_SPINE, PUBLISHED_VERSION, TENANT_A, "Published spine", "PUBLISHED", CREATOR),
            (OTHER_SPINE, OTHER_VERSION, TENANT_B, "Other tenant spine", "DRAFT", OTHER_CREATOR),
        ]
        for spine, version, tenant, name, status, owner in spines:
            c.execute(
                sa.text(
                    "INSERT INTO spines (id, tenant_id, name, cluster, cluster_code, pathway, "
                    "pathway_code, status, created_by) VALUES (:id, :t, :name, 'c', 'c', 'p', 'p', "
                    "CAST(:status AS spine_status), :owner)"
                ),
                {"id": spine, "t": tenant, "name": name, "status": status, "owner": owner},
            )
            c.execute(
                sa.text(
                    "INSERT INTO spine_versions (id, tenant_id, spine_id, version_number, status, "
                    "created_by) VALUES (:id, :t, :spine, 1, CAST(:status AS spine_status), :owner)"
                ),
                {"id": version, "t": tenant, "spine": spine, "status": status, "owner": owner},
            )
        # One national row on the draft version, with a value in every national column.
        columns = ", ".join(NATIONAL_FIELDS)
        placeholders = ", ".join(f":{name}" for name in NATIONAL_FIELDS)
        c.execute(
            sa.text(
                "INSERT INTO spine_rows (id, tenant_id, spine_version_id, row_order, "
                f"certificates, {columns}) VALUES (:id, :t, :version, 1, '[]', {placeholders})"
            ),
            {
                "id": uuid.uuid4(),
                "t": TENANT_A,
                "version": DRAFT_VERSION,
                **ROW_VALUES,
            },
        )
    monkeypatch.setenv("SPINE_ENV", "local")
    monkeypatch.setenv("SPINE_LOCAL_AUTH_SECRET", SECRET)
    monkeypatch.setenv(
        "SPINE_LOCAL_DATABASE_URL", runtime(database).url.render_as_string(hide_password=False)
    )
    monkeypatch.setenv("SPINE_LOCAL_API_HOST", "testserver")
    return database


def headers(user, tenant):
    token, _ = issue_token(subject=str(user), tenant_ids=[tenant], secret=SECRET)
    return {"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant)}


def test_creator_creates_a_draft_spine_with_version_one(api):
    client = TestClient(create_app())
    response = client.post(
        "/api/v1/spines", json={"title": "  New spine  "}, headers=headers(CREATOR, TENANT_A)
    )
    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "New spine"
    assert body["created_by"] == str(CREATOR)
    with api.connect() as c:
        status = c.execute(
            sa.text(
                "SELECT v.status, v.version_number FROM spine_versions v "
                "JOIN spines s ON s.current_version_id = v.id WHERE s.id = :id"
            ),
            {"id": body["id"]},
        ).one()
    assert (status.status, status.version_number) == ("DRAFT", 1)


@pytest.mark.parametrize("user", [VIEWER, SME])
def test_only_creator_and_admin_roles_can_create(api, user):
    client = TestClient(create_app())
    response = client.post("/api/v1/spines", json={"title": "x"}, headers=headers(user, TENANT_A))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


@pytest.mark.parametrize("title", ["", "x" * 256])
def test_invalid_title_is_rejected(api, title):
    client = TestClient(create_app())
    response = client.post(
        "/api/v1/spines", json={"title": title}, headers=headers(CREATOR, TENANT_A)
    )
    assert response.status_code == 422


def test_viewer_lists_only_published_spines(api):
    client = TestClient(create_app())
    response = client.get("/api/v1/spines", headers=headers(VIEWER, TENANT_A))
    assert response.status_code == 200
    assert [s["id"] for s in response.json()["items"]] == [str(PUBLISHED_SPINE)]


def test_creator_lists_own_spines_and_sme_sees_none_unassigned(api):
    # Reference rule (role-scoped list): a creator sees spines they created; an SME sees only
    # spines assigned or reviewed by them, and never drafts. Both seeded spines belong to CREATOR.
    client = TestClient(create_app())
    creator_ids = {
        s["id"]
        for s in client.get("/api/v1/spines", headers=headers(CREATOR, TENANT_A)).json()["items"]
    }
    assert creator_ids == {str(DRAFT_SPINE), str(PUBLISHED_SPINE)}
    sme = client.get("/api/v1/spines", headers=headers(SME, TENANT_A)).json()
    assert sme == {"items": [], "total": 0}


def test_viewer_gets_404_for_a_draft_spine(api):
    client = TestClient(create_app())
    response = client.get(f"/api/v1/spines/{DRAFT_SPINE}", headers=headers(VIEWER, TENANT_A))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_get_spine_returns_title_and_owner(api):
    client = TestClient(create_app())
    response = client.get(f"/api/v1/spines/{DRAFT_SPINE}", headers=headers(CREATOR, TENANT_A))
    assert response.status_code == 200
    assert response.json() == {
        "id": str(DRAFT_SPINE),
        "title": "Draft spine",
        "created_by": str(CREATOR),
    }


def test_tenant_b_cannot_read_tenant_a_spines_or_rows(api):
    client = TestClient(create_app())
    other = headers(OTHER_CREATOR, TENANT_B)
    assert client.get(f"/api/v1/spines/{DRAFT_SPINE}", headers=other).status_code == 404
    assert client.get(f"/api/v1/spines/{DRAFT_SPINE}/versions", headers=other).status_code == 404
    rows = client.get(f"/api/v1/spines/{DRAFT_SPINE}/versions/{DRAFT_VERSION}/rows", headers=other)
    assert rows.status_code == 404
    listed = client.get("/api/v1/spines", headers=other).json()
    assert [s["id"] for s in listed["items"]] == [str(OTHER_SPINE)]


def test_token_for_tenant_a_cannot_be_used_against_tenant_b(api):
    client = TestClient(create_app())
    token, _ = issue_token(subject=str(CREATOR), tenant_ids=[TENANT_A], secret=SECRET)
    response = client.get(
        "/api/v1/spines", headers={"Authorization": f"Bearer {token}", "X-Tenant-Id": str(TENANT_B)}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "TENANT_DENIED"


def test_versions_list_hides_drafts_from_viewers(api):
    client = TestClient(create_app())
    creator = client.get(
        f"/api/v1/spines/{PUBLISHED_SPINE}/versions", headers=headers(CREATOR, TENANT_A)
    )
    viewer = client.get(
        f"/api/v1/spines/{PUBLISHED_SPINE}/versions", headers=headers(VIEWER, TENANT_A)
    )
    assert [v["status"] for v in creator.json()] == ["PUBLISHED"]
    assert [v["status"] for v in viewer.json()] == ["PUBLISHED"]
    draft = client.get(f"/api/v1/spines/{DRAFT_SPINE}/versions", headers=headers(VIEWER, TENANT_A))
    assert draft.status_code == 404


def test_rows_return_the_fourteen_national_columns(api):
    client = TestClient(create_app())
    response = client.get(
        f"/api/v1/spines/{DRAFT_SPINE}/versions/{DRAFT_VERSION}/rows",
        headers=headers(CREATOR, TENANT_A),
    )
    assert response.status_code == 200
    (row,) = response.json()
    assert row["position"] == 1
    assert set(row["fields"]) == set(NATIONAL_HEADER)
    assert len(row["fields"]) == 14
    assert row["fields"][NATIONAL_HEADER[0]] == ROW_VALUES[NATIONAL_FIELDS[0]]


def test_viewer_cannot_read_rows_of_a_draft_version(api):
    client = TestClient(create_app())
    response = client.get(
        f"/api/v1/spines/{DRAFT_SPINE}/versions/{DRAFT_VERSION}/rows",
        headers=headers(VIEWER, TENANT_A),
    )
    assert response.status_code == 404


def test_unauthenticated_requests_are_refused(api):
    client = TestClient(create_app())
    assert client.get("/api/v1/spines").status_code == 401
    assert client.post("/api/v1/spines", json={"title": "x"}).status_code == 401
