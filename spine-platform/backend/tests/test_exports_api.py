"""National (CSV and XLSX) and CRE 233-column exports over HTTP, and the disabled crosswalk.

Real PostgreSQL on a disposable cluster. Exports read persisted rows and never write.
"""

import uuid

import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_reviews_api import ADMIN, _add_user
from test_spine_core_api import (  # noqa: F401 - api is a fixture
    CREATOR,
    DRAFT_SPINE,
    DRAFT_VERSION,
    OTHER_CREATOR,
    PUBLISHED_SPINE,
    PUBLISHED_VERSION,
    SME,
    TENANT_A,
    TENANT_B,
    VIEWER,
    api,
    headers,
)
from test_spine_transitions import GOOD_ROW

from spine_platform.export.national import NATIONAL_HEADER
from spine_platform.main import create_app

CSV_HEADER_LINE = ",".join(NATIONAL_HEADER)


def _seed_published_row(database):
    row_id = uuid.uuid4()
    columns = ", ".join(GOOD_ROW)
    placeholders = ", ".join(f":{name}" for name in GOOD_ROW)
    # Setup only: the production trigger forbids rows in a PUBLISHED version. Suspend user
    # triggers for this one superuser transaction so the fixture can build a published spine.
    with database.begin() as c:
        c.execute(sa.text("SET LOCAL session_replication_role = replica"))
        c.execute(
            sa.text(
                "INSERT INTO spine_rows (id, tenant_id, spine_version_id, row_order, certificates, "
                f"{columns}) VALUES (:id, :t, :version, 1, '[]', {placeholders})"
            ),
            {"id": row_id, "t": TENANT_A, "version": PUBLISHED_VERSION, **GOOD_ROW},
        )
    return row_id


def _seed_approved_authority(database, row_id):
    """One approved concept on the row, aligned to an active catalogue item.

    The CRE export blocks with CRE_NO_AUTHORITY_VALUES unless approved authority data exists.
    Setup only, under the same superuser trigger suspension as the row seed.
    """
    usmo_id = uuid.uuid4()
    concept_id = uuid.uuid4()
    version_id = uuid.uuid4()
    item_id = uuid.uuid4()
    with database.begin() as c:
        c.execute(sa.text("SET LOCAL session_replication_role = replica"))
        c.execute(
            sa.text(
                "INSERT INTO tenant_taxonomy_nodes (id, tenant_id, taxonomy_type, code, name, "
                "created_by) VALUES (:id, :t, 'K12_SUBJECT', 'MATH', 'Mathematics', :creator)"
            ),
            {"id": uuid.uuid4(), "t": TENANT_A, "creator": CREATOR},
        )
        c.execute(
            sa.text(
                "INSERT INTO usmo_entries (id, tenant_id, usmo_id, title, k12_subject_code, "
                "created_by) VALUES (:id, :t, 'USMO-TEST-1', 'Test USMO entry', 'MATH', :creator)"
            ),
            {"id": usmo_id, "t": TENANT_A, "creator": CREATOR},
        )
        c.execute(
            sa.text(
                "INSERT INTO concepts (id, tenant_id, spine_row_id, usmo_entry_id, label, "
                "status, created_by, decided_by, decided_at) VALUES (:id, :t, :row, :usmo, "
                "'Test concept', 'APPROVED', :creator, :sme, now())"
            ),
            {
                "id": concept_id,
                "t": TENANT_A,
                "row": row_id,
                "usmo": usmo_id,
                "creator": CREATOR,
                "sme": SME,
            },
        )
        c.execute(
            sa.text(
                "INSERT INTO tenant_catalog_versions (id, tenant_id, catalog_key, version_label, "
                "status, created_by, activated_at) VALUES (:id, :t, 'IND_AWS', 'test-1', "
                "'ACTIVE', :creator, now())"
            ),
            {"id": version_id, "t": TENANT_A, "creator": CREATOR},
        )
        c.execute(
            sa.text(
                "INSERT INTO tenant_catalog_items (id, tenant_id, catalog_version_id, "
                "external_id, title) VALUES (:id, :t, :version, 'AWS-TEST-1', 'Test item')"
            ),
            {"id": item_id, "t": TENANT_A, "version": version_id},
        )
        c.execute(
            sa.text(
                "INSERT INTO alignments (id, tenant_id, concept_id, catalog_item_id, "
                "alignment_type, status, created_by, decided_by, decided_at) VALUES (:id, :t, "
                ":concept, :item, 'ALIGNED_TO', 'APPROVED', :creator, :sme, now())"
            ),
            {
                "id": uuid.uuid4(),
                "t": TENANT_A,
                "concept": concept_id,
                "item": item_id,
                "creator": CREATOR,
                "sme": SME,
            },
        )


def _national(client, version, fmt="csv", user=CREATOR, tenant=TENANT_A, spine=PUBLISHED_SPINE):
    return client.get(
        f"/api/v1/spines/{spine}/versions/{version}/export/{fmt}",
        headers=headers(user, tenant),
    )


def test_creator_exports_published_csv_and_xlsx(api, database):  # noqa: F811
    _seed_published_row(database)
    client = TestClient(create_app())
    csv_response = _national(client, PUBLISHED_VERSION)
    assert csv_response.status_code == 200, csv_response.text
    assert csv_response.headers["content-type"].startswith("text/csv")
    lines = csv_response.text.splitlines()
    assert lines[0] == CSV_HEADER_LINE
    assert lines[1].startswith("C-1,")
    assert len(lines[1].split(",")) == 14
    xlsx = _national(client, PUBLISHED_VERSION, fmt="xlsx")
    assert xlsx.status_code == 200, xlsx.text
    assert "spreadsheetml" in xlsx.headers["content-type"]
    assert _national(client, PUBLISHED_VERSION, fmt="pdf").status_code == 404


def test_viewer_exports_published_only(api, database):  # noqa: F811
    _seed_published_row(database)
    client = TestClient(create_app())
    assert _national(client, PUBLISHED_VERSION, user=VIEWER).status_code == 200
    assert _national(client, DRAFT_VERSION, user=VIEWER, spine=DRAFT_SPINE).status_code == 404


def test_draft_versions_cannot_be_exported_and_other_tenants_see_nothing(api):  # noqa: F811
    client = TestClient(create_app())
    draft = _national(client, DRAFT_VERSION, spine=DRAFT_SPINE)
    assert draft.status_code == 409
    other = _national(client, PUBLISHED_VERSION, user=OTHER_CREATOR, tenant=TENANT_B)
    assert other.status_code == 404


def test_cre_export_returns_the_workbook_with_headers(api, database):  # noqa: F811
    _seed_approved_authority(database, _seed_published_row(database))
    client = TestClient(create_app())
    response = client.get(
        f"/api/v1/spines/{PUBLISHED_SPINE}/versions/{PUBLISHED_VERSION}/cre-export",
        headers=headers(SME, TENANT_A),
    )
    assert response.status_code == 200, response.text
    assert "spreadsheetml" in response.headers["content-type"]
    assert len(response.headers["X-Content-SHA256"]) == 64
    # One approved concept, aligned to one active catalogue item, gives one CRE row.
    assert response.headers["X-CRE-Row-Count"] == "1"
    draft = client.get(
        f"/api/v1/spines/{DRAFT_SPINE}/versions/{DRAFT_VERSION}/cre-export",
        headers=headers(CREATOR, TENANT_A),
    )
    assert draft.status_code == 409


def test_crosswalk_ships_disabled_and_stays_hidden(api, monkeypatch):  # noqa: F811
    monkeypatch.delenv("SPINE_CROSSWALK_ENABLED", raising=False)
    client = TestClient(create_app())
    status = client.get("/api/v1/crosswalk/status", headers=headers(CREATOR, TENANT_A))
    assert status.json() == {"enabled": False}
    assert (
        client.get("/api/v1/crosswalk/candidates", headers=headers(CREATOR, TENANT_A)).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/crosswalk/candidates/generate", headers=headers(CREATOR, TENANT_A)
        ).status_code
        == 403
    )


def test_crosswalk_when_enabled_is_admin_only_and_not_implemented(api, monkeypatch, database):  # noqa: F811
    monkeypatch.setenv("SPINE_CROSSWALK_ENABLED", "true")
    _add_user(database, ADMIN, "admin@local.invalid", "ADMIN", TENANT_A)
    client = TestClient(create_app())
    assert client.get("/api/v1/crosswalk/candidates", headers=headers(SME, TENANT_A)).json() == []
    assert (
        client.post(
            "/api/v1/crosswalk/candidates/generate", headers=headers(CREATOR, TENANT_A)
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/crosswalk/candidates/generate", headers=headers(ADMIN, TENANT_A)
        ).status_code
        == 501
    )
