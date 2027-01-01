# ruff: noqa: F811 - pytest fixtures are reused by name from the core API module.
"""Spine list (GET /api/v1/spines): role scope, filters, pagination and item fields.

Port of the reference list contract: {"items": [...], "total": n}, with the reference's item fields.
"""

import uuid

import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_spine_core_api import (  # noqa: F401 - api is a fixture
    CREATOR,
    DRAFT_SPINE,
    OTHER_SPINE,
    PUBLISHED_SPINE,
    SME,
    TENANT_A,
    VIEWER,
    api,
    headers,
)

from spine_platform.main import create_app

ADMIN = uuid.UUID("60000000-0000-4000-8000-0000000000b2")
EXTRA_SPINE = uuid.UUID("70000000-0000-4000-8000-0000000000c1")
ITEM_FIELDS = {
    "id",
    "name",
    "cluster",
    "cluster_code",
    "pathway",
    "pathway_code",
    "status",
    "current_version_id",
    "created_by",
    "created_by_name",
    "assigned_sme_id",
    "assigned_sme_name",
    "review_due_date",
    "enrichment_status",
    "created_at",
    "updated_at",
    "unpack_status",
    "unpack_committed_batches",
    "unpack_total_batches",
    "unpack_subject",
}


def _listing(client, user, tenant=TENANT_A, query=""):
    return client.get(f"/api/v1/spines{query}", headers=headers(user, tenant)).json()


def _ids(body):
    return [item["id"] for item in body["items"]]


def test_filters_by_status_name_cluster_and_pathway(api):
    client = TestClient(create_app())
    published = _listing(client, CREATOR, query="?status=PUBLISHED")
    assert _ids(published) == [str(PUBLISHED_SPINE)]
    assert published["total"] == 1
    assert _ids(_listing(client, CREATOR, query="?q=published")) == [str(PUBLISHED_SPINE)]
    # The search is a literal substring, so % does not match everything.
    assert _listing(client, CREATOR, query="?q=%25")["total"] == 0
    assert _listing(client, CREATOR, query="?cluster=c")["total"] == 2
    assert _listing(client, CREATOR, query="?pathway=nope")["total"] == 0


def test_invalid_filters_are_refused(api):
    client = TestClient(create_app())
    assert (
        client.get("/api/v1/spines?status=BOGUS", headers=headers(CREATOR, TENANT_A)).status_code
        == 422
    )
    assert (
        client.get("/api/v1/spines?limit=0", headers=headers(CREATOR, TENANT_A)).status_code == 422
    )
    assert (
        client.get("/api/v1/spines?sort=sideways", headers=headers(CREATOR, TENANT_A)).status_code
        == 422
    )


def test_pagination_reports_the_full_total(api):
    client = TestClient(create_app())
    first = _listing(client, CREATOR, query="?limit=1&offset=0")
    second = _listing(client, CREATOR, query="?limit=1&offset=1")
    assert first["total"] == second["total"] == 2
    assert len(first["items"]) == len(second["items"]) == 1
    assert _ids(first) != _ids(second)


def test_viewer_sees_only_published_spines(api):
    client = TestClient(create_app())
    assert _ids(_listing(client, VIEWER)) == [str(PUBLISHED_SPINE)]


def test_sme_sees_assigned_non_draft_spines_only(api):
    with api.begin() as c:
        c.execute(
            sa.text("UPDATE spines SET assigned_sme_id = :sme WHERE id IN (:d, :p)"),
            {"sme": SME, "d": DRAFT_SPINE, "p": PUBLISHED_SPINE},
        )
    client = TestClient(create_app())
    assert _ids(_listing(client, SME)) == [str(PUBLISHED_SPINE)]


def _add_admin_and_extra_draft(engine):
    with engine.begin() as c:
        c.execute(
            sa.text(
                "INSERT INTO users (id, email, name, role, cognito_sub, is_active) "
                "VALUES (:id, 'list-admin@local.invalid', 'List Admin', "
                "CAST('ADMIN' AS user_role), :sub, true)"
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
        c.execute(
            sa.text(
                "INSERT INTO spines (id, tenant_id, name, cluster, cluster_code, pathway, "
                "pathway_code, status, created_by) VALUES (:id, :t, 'SME draft', 'c', 'c', 'p', "
                "'p', CAST('DRAFT' AS spine_status), :owner)"
            ),
            {"id": EXTRA_SPINE, "t": TENANT_A, "owner": SME},
        )


def test_creator_does_not_see_another_users_draft_but_admin_sees_all_in_tenant(api):
    _add_admin_and_extra_draft(api)
    client = TestClient(create_app())
    creator_ids = set(_ids(_listing(client, CREATOR)))
    assert str(EXTRA_SPINE) not in creator_ids
    admin_ids = set(_ids(_listing(client, ADMIN)))
    assert admin_ids == {str(DRAFT_SPINE), str(PUBLISHED_SPINE), str(EXTRA_SPINE)}
    assert str(OTHER_SPINE) not in admin_ids


def test_items_carry_the_reference_fields_and_owner_name(api):
    client = TestClient(create_app())
    body = _listing(client, CREATOR, query="?status=DRAFT")
    item = body["items"][0]
    assert set(item) == ITEM_FIELDS
    assert item["status"] == "DRAFT"
    assert "current_version_id" in item
    with api.connect() as c:
        owner_name = c.execute(
            sa.text("SELECT name FROM users WHERE id = :id"), {"id": CREATOR}
        ).scalar_one()
    assert item["created_by_name"] == owner_name
    assert item["enrichment_status"] is None
    assert item["unpack_status"] is None
