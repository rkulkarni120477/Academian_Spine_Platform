"""Catalogue versions, items, activation and concept alignments (Phase E, reference model).

Real PostgreSQL on a disposable cluster. The decision route runs on the human-approver role.
"""

import uuid

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_reviews_api import ADMIN, _add_user
from test_spine_core_api import (  # noqa: F401 - api is a fixture
    CREATOR,
    OTHER_CREATOR,
    SME,
    TENANT_A,
    TENANT_B,
    VIEWER,
    api,
    headers,
)
from test_tenancy import runtime
from test_usmo_api import (  # noqa: F401 - helpers shared with the USMO suite
    OTHER_SME,
    _entry_id,
    _env,
    _import,
    _propose,
    _spine_row,
)

from spine_platform.main import create_app

CATALOG_CSV = (
    "external_id,title,uri\n"
    "CAT-1,Reasoning standard,https://standards.example.org/cat-1\n"
    "CAT-2,Modelling standard,\n"
)


OTHER_ADMIN = uuid.UUID("60000000-0000-4000-8000-0000000000c2")


@pytest.fixture(autouse=True)
def _admin_member(api, database):  # noqa: F811 - api seeds the tenants and creator users
    _add_user(database, ADMIN, "admin@local.invalid", "ADMIN", TENANT_A)


def _import_catalog(client, user=ADMIN, tenant=TENANT_A, content=CATALOG_CSV, label="2026.1"):
    return client.post(
        "/api/v1/catalogs/versions/import",
        json={
            "catalog_key": "state-standards",
            "version_label": label,
            "format": "csv",
            "content": content,
        },
        headers=headers(user, tenant),
    )


def _activate(client, version_id, user=ADMIN, tenant=TENANT_A):
    return client.post(
        f"/api/v1/catalogs/versions/{version_id}/activate", headers=headers(user, tenant)
    )


def _item_id(database, external_id):
    with database.begin() as c:
        return str(
            c.execute(
                sa.text("SELECT id FROM tenant_catalog_items WHERE external_id = :e"),
                {"e": external_id},
            ).scalar_one()
        )


def _align(client, concept, item, user=CREATOR, tenant=TENANT_A, alignment_type="STANDARD"):
    return client.post(
        "/api/v1/usmo/alignments",
        json={
            "concept_id": concept,
            "catalog_item_id": item,
            "alignment_type": alignment_type,
            "rationale": "Same skill",
        },
        headers=headers(user, tenant),
    )


def test_only_an_admin_imports_and_bad_files_are_refused(api):  # noqa: F811
    client = TestClient(create_app())
    assert _import_catalog(client, user=CREATOR).status_code == 403
    created = _import_catalog(client)
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "DRAFT"
    assert _import_catalog(client).status_code == 422
    bad_uri = _import_catalog(
        client, label="2026.2", content="external_id,title,uri\nX-1,T,ftp://example.org/x\n"
    )
    assert bad_uri.status_code == 422
    assert "http or https" in bad_uri.json()["error"]["message"]
    bad_key = client.post(
        "/api/v1/catalogs/versions/import",
        json={
            "catalog_key": "Bad Key",
            "version_label": "1",
            "format": "csv",
            "content": CATALOG_CSV,
        },
        headers=headers(ADMIN, TENANT_A),
    )
    assert bad_key.status_code == 422


def test_creators_and_sme_read_versions_and_viewers_do_not(api):  # noqa: F811
    client = TestClient(create_app())
    _import_catalog(client)
    assert (
        client.get("/api/v1/catalogs/versions", headers=headers(CREATOR, TENANT_A)).status_code
        == 200
    )
    assert (
        client.get("/api/v1/catalogs/versions", headers=headers(SME, TENANT_A)).status_code == 200
    )
    assert (
        client.get("/api/v1/catalogs/versions", headers=headers(VIEWER, TENANT_A)).status_code
        == 403
    )


def test_activation_happens_once_and_only_by_an_admin(api, database):  # noqa: F811
    client = TestClient(create_app())
    version = _import_catalog(client).json()
    assert _activate(client, version["id"], user=CREATOR).status_code == 403
    _add_user(database, OTHER_ADMIN, "other-admin@local.invalid", "ADMIN", TENANT_B)
    assert _activate(client, version["id"], tenant=TENANT_B, user=OTHER_ADMIN).status_code == 404
    activated = _activate(client, version["id"])
    assert activated.status_code == 200, activated.text
    assert activated.json()["status"] == "ACTIVE"
    assert activated.json()["activated_at"] is not None
    again = _activate(client, version["id"])
    assert again.status_code == 422


def test_api_role_cannot_change_items_or_version_labels(api, database):  # noqa: F811
    client = TestClient(create_app())
    _import_catalog(client)
    api_engine = runtime(database, "test_api")
    try:
        for statement in [
            "UPDATE tenant_catalog_items SET title = 'changed'",
            "DELETE FROM tenant_catalog_items",
            "UPDATE tenant_catalog_versions SET version_label = 'changed'",
            "DELETE FROM tenant_catalog_versions",
        ]:
            with pytest.raises(sa.exc.DBAPIError):
                with api_engine.begin() as c:
                    c.execute(sa.text(statement))
    finally:
        api_engine.dispose()


def test_creator_aligns_a_concept_and_a_human_decides_once(api, monkeypatch, database):  # noqa: F811
    _env(monkeypatch, database)
    client = TestClient(create_app())
    _import(client)
    version = _import_catalog(client).json()
    _activate(client, version["id"])
    row = _spine_row(client)
    concept = _propose(client, row, _entry_id(client)).json()["id"]
    item = _item_id(database, "CAT-1")

    proposed = _align(client, concept, item)
    assert proposed.status_code == 201, proposed.text
    assert proposed.json()["status"] == "PROPOSED"
    alignment = proposed.json()["id"]

    assert _decide(client, alignment, "APPROVE", user=CREATOR).status_code == 403
    approved = _decide(client, alignment, "APPROVE", user=SME)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    again = _decide(client, alignment, "REJECT", user=SME)
    assert again.status_code == 422
    with database.begin() as c:
        status = c.execute(
            sa.text("SELECT status FROM alignments WHERE id = :id"), {"id": alignment}
        ).scalar_one()
    assert status == "APPROVED"


def _decide(client, alignment, decision, user):
    return client.post(
        f"/api/v1/usmo/alignments/{alignment}/decision",
        json={"decision": decision},
        headers=headers(user, TENANT_A),
    )


def test_alignment_rules_and_tenant_isolation(api, monkeypatch, database):  # noqa: F811
    _env(monkeypatch, database)
    client = TestClient(create_app())
    _import(client)
    version = _import_catalog(client).json()
    _activate(client, version["id"])
    row = _spine_row(client)
    concept = _propose(client, row, _entry_id(client)).json()["id"]
    item = _item_id(database, "CAT-2")

    lowercase = _align(client, concept, item, alignment_type="standard")
    assert lowercase.status_code == 422
    assert _align(client, concept, item, user=VIEWER).status_code == 403
    assert _align(client, concept, item, user=SME).status_code == 403

    other = _align(client, concept, item, user=OTHER_CREATOR, tenant=TENANT_B)
    assert other.status_code == 404
    assert (
        client.get("/api/v1/catalogs/versions", headers=headers(OTHER_CREATOR, TENANT_B)).json()
        == []
    )

    alignment = _align(client, concept, item).json()["id"]
    _add_user(database, OTHER_SME, "other-sme@local.invalid", "SME_REVIEWER", TENANT_B)
    cross = client.post(
        f"/api/v1/usmo/alignments/{alignment}/decision",
        json={"decision": "APPROVE"},
        headers=headers(OTHER_SME, TENANT_B),
    )
    assert cross.status_code == 404
