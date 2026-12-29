"""Integration tests for Spine authoring: roles, revisions, status guard, clones, tenant isolation."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from tests.conftest import PASSWORD, requires_db
from tests.helpers import seed_tenant, seed_user

pytestmark = requires_db

SPINES = "/api/v1/spines"


@pytest.fixture
def client(clean_db: None, reset_limiter: None) -> Iterator[TestClient]:  # noqa: ARG001
    from app.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def _token(client: TestClient, tenant: str, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD},
        headers={"X-Tenant-Slug": tenant},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}", "X-Tenant-Slug": tenant}


@pytest.fixture
def world(owner_engine: Any) -> dict[str, Any]:
    alpha = seed_tenant(owner_engine, "alpha")
    bravo = seed_tenant(owner_engine, "bravo")
    seed_user(
        owner_engine,
        email="creator@alpha.example.com",
        password=PASSWORD,
        tenant_id=alpha,
        role="CREATOR",
    )
    seed_user(
        owner_engine,
        email="other@alpha.example.com",
        password=PASSWORD,
        tenant_id=alpha,
        role="CREATOR",
    )
    seed_user(
        owner_engine,
        email="sme@alpha.example.com",
        password=PASSWORD,
        tenant_id=alpha,
        role="SME_REVIEWER",
    )
    seed_user(
        owner_engine,
        email="viewer@alpha.example.com",
        password=PASSWORD,
        tenant_id=alpha,
        role="VIEWER",
    )
    seed_user(
        owner_engine,
        email="admin@alpha.example.com",
        password=PASSWORD,
        tenant_id=alpha,
        role="ADMIN",
    )
    seed_user(
        owner_engine,
        email="creator@bravo.example.com",
        password=PASSWORD,
        tenant_id=bravo,
        role="CREATOR",
    )
    return {"owner": owner_engine}


def _row_payload(course_id: str = "C-100", **extra: str) -> dict[str, str]:
    fields = {
        "Course_ID_National": course_id,
        "National_Cluster": "Cluster A",
        "National_Pathway": "Pathway A",
        "Course_Level": "Introductory",
        "Competency_Domain": "Domain",
        "National_Skill_Statement": f"Statement for {course_id}",
        "Target_Credential": "Cred",
        "Exam_Objective_ID": "EO-1",
        "Workplace_Skill_Code (CES)": "CES-1",
        "Required_Tool_Category": "Tools",
        "Foundation_Standard_Ref": "FS-1",
        "Blooms_Level": "Apply",
        "Suggested_Instr_Hours": "10",
        "Assessment_Method": "Quiz",
    }
    fields.update(extra)
    return fields


def _create_spine(
    client: TestClient, headers: dict[str, str], title: str = "Cyber Pathway"
) -> dict[str, Any]:
    resp = client.post(SPINES, json={"title": title}, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _first_version(client: TestClient, headers: dict[str, str], spine_id: str) -> dict[str, Any]:
    versions = client.get(f"{SPINES}/{spine_id}/versions", headers=headers).json()
    return versions[0]


def test_creator_creates_spine_with_draft_version_one(
    client: TestClient, world: dict[str, Any]
) -> None:
    headers = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, headers)
    version = _first_version(client, headers, spine["id"])
    assert version["version_number"] == 1
    assert version["status"] == "DRAFT"
    assert version["parent_version_id"] is None


def test_viewer_cannot_create_spine(client: TestClient, world: dict[str, Any]) -> None:
    headers = _token(client, "alpha", "viewer@alpha.example.com")
    resp = client.post(SPINES, json={"title": "Nope"}, headers=headers)
    assert resp.status_code == 403


def test_sme_can_read_but_not_write(client: TestClient, world: dict[str, Any]) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, creator)
    version = _first_version(client, creator, spine["id"])
    sme = _token(client, "alpha", "sme@alpha.example.com")

    assert client.get(f"{SPINES}/{spine['id']}", headers=sme).status_code == 200
    denied = client.post(
        f"{SPINES}/{spine['id']}/versions/{version['id']}/rows",
        json={"fields": _row_payload()},
        headers=sme,
    )
    assert denied.status_code == 403


def test_creator_cannot_edit_another_creators_spine(
    client: TestClient, world: dict[str, Any]
) -> None:
    owner = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, owner)
    version = _first_version(client, owner, spine["id"])
    other = _token(client, "alpha", "other@alpha.example.com")

    # Reading is allowed for SME and creators in the tenant; writing is owner-only.
    resp = client.post(
        f"{SPINES}/{spine['id']}/versions/{version['id']}/rows",
        json={"fields": _row_payload()},
        headers=other,
    )
    assert resp.status_code == 403


def test_admin_can_write_any_spine_in_tenant(client: TestClient, world: dict[str, Any]) -> None:
    owner = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, owner)
    version = _first_version(client, owner, spine["id"])
    admin = _token(client, "alpha", "admin@alpha.example.com")
    resp = client.post(
        f"{SPINES}/{spine['id']}/versions/{version['id']}/rows",
        json={"fields": _row_payload()},
        headers=admin,
    )
    assert resp.status_code == 201


def test_add_row_then_edit_with_revision_and_reject_stale_revision(
    client: TestClient, world: dict[str, Any]
) -> None:
    headers = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, headers)
    version = _first_version(client, headers, spine["id"])
    base = f"{SPINES}/{spine['id']}/versions/{version['id']}/rows"

    row = client.post(base, json={"fields": _row_payload()}, headers=headers).json()
    assert row["content_revision"] == 1

    edit = client.patch(
        f"{base}/{row['id']}",
        json={"content_revision": 1, "fields": {"Suggested_Instr_Hours": "20"}},
        headers=headers,
    )
    assert edit.status_code == 200
    assert edit.json()["content_revision"] == 2
    assert edit.json()["fields"]["Suggested_Instr_Hours"] == "20"

    stale = client.patch(
        f"{base}/{row['id']}",
        json={"content_revision": 1, "fields": {"Suggested_Instr_Hours": "30"}},
        headers=headers,
    )
    assert stale.status_code == 409


def test_contract_violation_is_rejected_on_write(client: TestClient, world: dict[str, Any]) -> None:
    headers = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, headers)
    version = _first_version(client, headers, spine["id"])
    base = f"{SPINES}/{spine['id']}/versions/{version['id']}/rows"
    resp = client.post(base, json={"fields": _row_payload(Course_Level="Expert")}, headers=headers)
    assert resp.status_code == 422


def test_unknown_column_is_rejected(client: TestClient, world: dict[str, Any]) -> None:
    headers = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, headers)
    version = _first_version(client, headers, spine["id"])
    base = f"{SPINES}/{spine['id']}/versions/{version['id']}/rows"
    payload = _row_payload()
    payload["Made_Up_Column"] = "x"
    assert client.post(base, json={"fields": payload}, headers=headers).status_code == 422


def test_duplicate_course_id_in_same_version_is_conflict(
    client: TestClient, world: dict[str, Any]
) -> None:
    headers = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, headers)
    version = _first_version(client, headers, spine["id"])
    base = f"{SPINES}/{spine['id']}/versions/{version['id']}/rows"
    assert (
        client.post(base, json={"fields": _row_payload("DUP")}, headers=headers).status_code == 201
    )
    assert (
        client.post(base, json={"fields": _row_payload("DUP")}, headers=headers).status_code == 409
    )


def test_clone_copies_rows_and_records_lineage_without_touching_source(
    client: TestClient, world: dict[str, Any]
) -> None:
    headers = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, headers)
    source = _first_version(client, headers, spine["id"])
    base = f"{SPINES}/{spine['id']}/versions/{source['id']}/rows"
    client.post(base, json={"fields": _row_payload("K-1")}, headers=headers)

    clone = client.post(f"{SPINES}/{spine['id']}/versions/{source['id']}/clone", headers=headers)
    assert clone.status_code == 201
    body = clone.json()
    assert body["version_number"] == 2
    assert body["status"] == "DRAFT"
    assert body["parent_version_id"] == source["id"]

    cloned_rows = client.get(
        f"{SPINES}/{spine['id']}/versions/{body['id']}/rows", headers=headers
    ).json()
    assert [r["fields"]["Course_ID_National"] for r in cloned_rows] == ["K-1"]
    source_rows = client.get(base, headers=headers).json()
    assert len(source_rows) == 1


@pytest.mark.parametrize("status_value", ["APPROVED", "PUBLISHED", "IN_REVIEW", "GENERATING"])
def test_protected_versions_are_never_mutated(
    client: TestClient, world: dict[str, Any], status_value: str
) -> None:
    headers = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, headers)
    version = _first_version(client, headers, spine["id"])
    base = f"{SPINES}/{spine['id']}/versions/{version['id']}/rows"
    row = client.post(base, json={"fields": _row_payload()}, headers=headers).json()

    owner: Any = world["owner"]
    with owner.begin() as conn:
        conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": _tenant_id(owner)})
        conn.execute(
            text("UPDATE spine_versions SET status = CAST(:s AS version_status) WHERE id = :id"),
            {"s": status_value, "id": version["id"]},
        )

    edit = client.patch(
        f"{base}/{row['id']}",
        json={"content_revision": 1, "fields": {"Suggested_Instr_Hours": "99"}},
        headers=headers,
    )
    assert edit.status_code == 409
    add = client.post(base, json={"fields": _row_payload("NEW-1")}, headers=headers)
    assert add.status_code == 409


def _tenant_id(owner: Any) -> str:
    with owner.connect() as conn:
        return str(conn.execute(text("SELECT id FROM tenants WHERE slug = 'alpha'")).scalar_one())


def test_other_tenant_cannot_see_or_touch_spine(client: TestClient, world: dict[str, Any]) -> None:
    alpha = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, alpha)
    version = _first_version(client, alpha, spine["id"])
    bravo = _token(client, "bravo", "creator@bravo.example.com")

    assert client.get(f"{SPINES}/{spine['id']}", headers=bravo).status_code == 404
    assert client.get(f"{SPINES}/{spine['id']}/versions", headers=bravo).status_code == 404
    assert (
        client.get(
            f"{SPINES}/{spine['id']}/versions/{version['id']}/rows", headers=bravo
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"{SPINES}/{spine['id']}/versions/{version['id']}/rows",
            json={"fields": _row_payload()},
            headers=bravo,
        ).status_code
        == 404
    )
    listing = client.get(SPINES, headers=bravo).json()
    assert all(item["id"] != spine["id"] for item in listing)


def test_validation_endpoint_reports_mechanical_warnings(
    client: TestClient, world: dict[str, Any]
) -> None:
    headers = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, headers)
    version = _first_version(client, headers, spine["id"])
    base = f"{SPINES}/{spine['id']}/versions/{version['id']}"
    client.post(f"{base}/rows", json={"fields": _row_payload("V-1")}, headers=headers)
    client.post(f"{base}/rows", json={"fields": _row_payload("V-2")}, headers=headers)
    report = client.get(f"{base}/validation", headers=headers).json()
    assert report["row_count"] == 2
    assert report["total_hours"] == 20
    assert report["passed"] is True


def test_spine_routes_require_authentication(client: TestClient, world: dict[str, Any]) -> None:
    assert client.get(SPINES).status_code == 401
    assert client.post(SPINES, json={"title": "x"}).status_code == 401
