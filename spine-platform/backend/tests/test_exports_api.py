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
    columns = ", ".join(GOOD_ROW)
    placeholders = ", ".join(f":{name}" for name in GOOD_ROW)
    with database.begin() as c:
        c.execute(
            sa.text(
                "INSERT INTO spine_rows (id, tenant_id, spine_version_id, row_order, certificates, "
                f"{columns}) VALUES (:id, :t, :version, 1, '[]', {placeholders})"
            ),
            {"id": uuid.uuid4(), "t": TENANT_A, "version": PUBLISHED_VERSION, **GOOD_ROW},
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
    _seed_published_row(database)
    client = TestClient(create_app())
    response = client.get(
        f"/api/v1/spines/{PUBLISHED_SPINE}/versions/{PUBLISHED_VERSION}/cre-export",
        headers=headers(SME, TENANT_A),
    )
    assert response.status_code == 200, response.text
    assert "spreadsheetml" in response.headers["content-type"]
    assert len(response.headers["X-Content-SHA256"]) == 64
    assert response.headers["X-CRE-Row-Count"] == "0"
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
