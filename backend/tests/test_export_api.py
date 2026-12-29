"""Export tests: national CSV and XLSX gates, cell safety, viewer visibility, and CRE asset integrity."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import openpyxl
import pytest
from fastapi.testclient import TestClient

from tests.conftest import PASSWORD, requires_db
from tests.helpers import seed_tenant, seed_user
from tests.test_spine_api import _create_spine, _first_version, _row_payload, _token

ASSETS = Path(__file__).resolve().parents[1] / "app" / "export" / "cre" / "assets"


@pytest.fixture
def client(clean_db: None, reset_limiter: None) -> Iterator[TestClient]:  # noqa: ARG001
    from app.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture
def people(owner_engine: Any) -> None:
    alpha = seed_tenant(owner_engine, "alpha")
    seed_user(
        owner_engine,
        email="creator@alpha.example.com",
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


def _approved(
    client: TestClient,
    creator: dict[str, str],
    sme: dict[str, str],
    sme_id: str,
    statement: str | None = None,
) -> tuple[str, str]:
    spine = _create_spine(client, creator)
    version = _first_version(client, creator, spine["id"])
    base = f"/api/v1/spines/{spine['id']}/versions/{version['id']}"
    extra = {"National_Skill_Statement": statement} if statement else {}
    client.post(f"{base}/rows", json={"fields": _row_payload("E-1", **extra)}, headers=creator)
    client.post(f"{base}/rows", json={"fields": _row_payload("E-2")}, headers=creator)
    client.post(f"{base}/assign-sme", json={"sme_user_id": sme_id}, headers=creator)
    client.post(f"{base}/submit", headers=creator)
    client.post(f"{base}/approve", headers=sme)
    return spine["id"], version["id"]


def _user_id(client: TestClient, headers: dict[str, str]) -> str:
    return client.get("/api/v1/auth/me", headers=headers).json()["user_id"]


@requires_db
def test_csv_export_has_the_fourteen_column_header_and_rows(
    client: TestClient, people: None
) -> None:  # noqa: ARG001
    creator = _token(client, "alpha", "creator@alpha.example.com")
    sme = _token(client, "alpha", "sme@alpha.example.com")
    spine_id, version_id = _approved(client, creator, sme, _user_id(client, sme))
    resp = client.get(
        f"/api/v1/spines/{spine_id}/versions/{version_id}/export/csv", headers=creator
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    reader = list(csv.reader(io.StringIO(resp.text)))
    assert len(reader[0]) == 14
    assert reader[0][0] == "Course_ID_National"
    assert [r[0] for r in reader[1:]] == ["E-1", "E-2"]


@requires_db
def test_xlsx_export_opens_with_header_and_data(client: TestClient, people: None) -> None:  # noqa: ARG001
    creator = _token(client, "alpha", "creator@alpha.example.com")
    sme = _token(client, "alpha", "sme@alpha.example.com")
    spine_id, version_id = _approved(client, creator, sme, _user_id(client, sme))
    resp = client.get(
        f"/api/v1/spines/{spine_id}/versions/{version_id}/export/xlsx", headers=creator
    )
    assert resp.status_code == 200
    sheet = openpyxl.load_workbook(io.BytesIO(resp.content)).active
    assert sheet is not None
    assert sheet.max_column == 14
    assert sheet.cell(1, 1).value == "Course_ID_National"
    assert sheet.cell(2, 1).value == "E-1"


@requires_db
def test_draft_versions_are_not_exportable(client: TestClient, people: None) -> None:  # noqa: ARG001
    creator = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, creator)
    version = _first_version(client, creator, spine["id"])
    resp = client.get(
        f"/api/v1/spines/{spine['id']}/versions/{version['id']}/export/csv", headers=creator
    )
    assert resp.status_code == 409


@requires_db
def test_formula_like_values_are_neutralised(client: TestClient, people: None) -> None:  # noqa: ARG001
    creator = _token(client, "alpha", "creator@alpha.example.com")
    sme = _token(client, "alpha", "sme@alpha.example.com")
    spine_id, version_id = _approved(
        client, creator, sme, _user_id(client, sme), statement='=HYPERLINK("http://x")'
    )
    body = client.get(
        f"/api/v1/spines/{spine_id}/versions/{version_id}/export/csv", headers=creator
    ).text
    assert "'=HYPERLINK" in body
    assert "\n=HYPERLINK" not in body


@requires_db
def test_viewer_sees_only_published_exports(client: TestClient, people: None) -> None:  # noqa: ARG001
    creator = _token(client, "alpha", "creator@alpha.example.com")
    sme = _token(client, "alpha", "sme@alpha.example.com")
    viewer = _token(client, "alpha", "viewer@alpha.example.com")
    spine_id, version_id = _approved(client, creator, sme, _user_id(client, sme))
    # Approved but not published: invisible to viewers.
    assert (
        client.get(
            f"/api/v1/spines/{spine_id}/versions/{version_id}/export/csv", headers=viewer
        ).status_code
        == 404
    )
    client.post(f"/api/v1/spines/{spine_id}/versions/{version_id}/publish", headers=creator)
    assert (
        client.get(
            f"/api/v1/spines/{spine_id}/versions/{version_id}/export/csv", headers=viewer
        ).status_code
        == 200
    )


@requires_db
def test_unknown_export_format_is_not_found(client: TestClient, people: None) -> None:  # noqa: ARG001
    creator = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, creator)
    version = _first_version(client, creator, spine["id"])
    resp = client.get(
        f"/api/v1/spines/{spine['id']}/versions/{version['id']}/export/pdf", headers=creator
    )
    assert resp.status_code == 404


def test_cre_template_and_profile_match_their_recorded_hashes() -> None:
    profile = json.loads((ASSETS / "cre_usmo_v1.json").read_text(encoding="utf-8"))
    template_bytes = (ASSETS / profile["template_filename"]).read_bytes()
    assert hashlib.sha256(template_bytes).hexdigest() == profile["template_sha256"]
    assert profile["column_count"] == 233
    assert profile["groups"] and len(profile["groups"]) == 78
