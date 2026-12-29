"""Integration tests: tenant user directory, review queue, and spine latest_status."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import directory
from tests.conftest import PASSWORD, requires_db
from tests.helpers import seed_tenant, seed_user
from tests.test_review_api import _base, _ready_draft
from tests.test_spine_api import _create_spine, _first_version, _token

pytestmark = requires_db

SPINES = "/api/v1/spines"
USERS = "/api/v1/directory/users"
QUEUE = "/api/v1/reviews/queue"


@pytest.fixture
def client(clean_db: None, reset_limiter: None) -> Iterator[TestClient]:  # noqa: ARG001
    from app.main import create_app

    app: FastAPI = create_app()
    # main.py is registered by the lead; the test app mounts the directory router itself.
    app.include_router(directory.router)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def people(owner_engine: Any) -> dict[str, Any]:
    alpha = seed_tenant(owner_engine, "alpha")
    bravo = seed_tenant(owner_engine, "bravo")
    ids: dict[str, Any] = {"alpha": alpha, "bravo": bravo}
    for key, role in [
        ("creator", "CREATOR"),
        ("sme", "SME_REVIEWER"),
        ("sme2", "SME_REVIEWER"),
        ("viewer", "VIEWER"),
        ("admin", "ADMIN"),
    ]:
        ids[key] = seed_user(
            owner_engine,
            email=f"{key}@alpha.example.com",
            password=PASSWORD,
            tenant_id=alpha,
            role=role,
        )
    ids["inactive"] = seed_user(
        owner_engine,
        email="gone@alpha.example.com",
        password=PASSWORD,
        tenant_id=alpha,
        role="SME_REVIEWER",
        active_membership=False,
    )
    ids["bravo_sme"] = seed_user(
        owner_engine,
        email="sme@bravo.example.com",
        password=PASSWORD,
        tenant_id=bravo,
        role="SME_REVIEWER",
    )
    return ids


def test_directory_lists_active_tenant_users_without_secrets(
    client: TestClient, people: dict[str, Any]
) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    resp = client.get(USERS, headers=creator)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    emails = {u["email"] for u in body}
    assert "sme@alpha.example.com" in emails
    assert "gone@alpha.example.com" not in emails
    assert "sme@bravo.example.com" not in emails  # other tenant never leaks
    for user in body:
        assert set(user) == {"id", "name", "email", "role", "is_active"}
        assert user["is_active"] is True


def test_admin_can_include_inactive_users(client: TestClient, people: dict[str, Any]) -> None:
    admin = _token(client, "alpha", "admin@alpha.example.com")
    body = client.get(f"{USERS}?include_inactive=true", headers=admin).json()
    gone = [u for u in body if u["email"] == "gone@alpha.example.com"]
    assert len(gone) == 1
    assert gone[0]["is_active"] is False


def test_creator_cannot_include_inactive_users(client: TestClient, people: dict[str, Any]) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    resp = client.get(f"{USERS}?include_inactive=true", headers=creator)
    assert resp.status_code == 403


def test_directory_filters_by_role(client: TestClient, people: dict[str, Any]) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    body = client.get(f"{USERS}?role=SME_REVIEWER", headers=creator).json()
    assert body and all(u["role"] == "SME_REVIEWER" for u in body)


def test_directory_denies_viewer_sme_and_anonymous(
    client: TestClient, people: dict[str, Any]
) -> None:
    viewer = _token(client, "alpha", "viewer@alpha.example.com")
    sme = _token(client, "alpha", "sme@alpha.example.com")
    assert client.get(USERS, headers=viewer).status_code == 403
    assert client.get(USERS, headers=sme).status_code == 403
    assert client.get(USERS).status_code == 401


def test_queue_shows_assigned_versions_to_sme_only(
    client: TestClient, people: dict[str, Any]
) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    sme = _token(client, "alpha", "sme@alpha.example.com")
    sme2 = _token(client, "alpha", "sme2@alpha.example.com")
    spine, version = _ready_draft(client, creator, people["sme"])
    assert client.post(f"{_base(spine['id'], version['id'])}/submit", headers=creator).is_success

    mine = client.get(QUEUE, headers=sme).json()
    assert [i["version_id"] for i in mine] == [version["id"]]
    assert mine[0]["status"] == "IN_REVIEW"
    assert mine[0]["spine_title"] == spine["title"]
    assert client.get(QUEUE, headers=sme2).json() == []


def test_queue_shows_all_versions_to_admin(client: TestClient, people: dict[str, Any]) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    admin = _token(client, "alpha", "admin@alpha.example.com")
    spine, version = _ready_draft(client, creator, people["sme"])
    client.post(f"{_base(spine['id'], version['id'])}/submit", headers=creator)
    ids = [i["version_id"] for i in client.get(QUEUE, headers=admin).json()]
    assert version["id"] in ids


def test_queue_denies_creator_viewer_and_anonymous(
    client: TestClient, people: dict[str, Any]
) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    viewer = _token(client, "alpha", "viewer@alpha.example.com")
    assert client.get(QUEUE, headers=creator).status_code == 403
    assert client.get(QUEUE, headers=viewer).status_code == 403
    assert client.get(QUEUE).status_code == 401


def test_queue_excludes_draft_versions(client: TestClient, people: dict[str, Any]) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    sme = _token(client, "alpha", "sme@alpha.example.com")
    _ready_draft(client, creator, people["sme"])  # still DRAFT, not submitted
    assert client.get(QUEUE, headers=sme).json() == []


def test_spine_list_carries_latest_status(client: TestClient, people: dict[str, Any]) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, creator, "Status Pathway")
    body = client.get(SPINES, headers=creator).json()
    row = next(s for s in body if s["id"] == spine["id"])
    assert row["latest_status"] == "DRAFT"

    version = _first_version(client, creator, spine["id"])
    clone = client.post(f"{_base(spine['id'], version['id'])}/clone", headers=creator)
    assert clone.status_code == 201, clone.text
    row = next(s for s in client.get(SPINES, headers=creator).json() if s["id"] == spine["id"])
    assert row["latest_status"] == "DRAFT"


def test_viewer_list_status_reflects_published_only(
    client: TestClient, people: dict[str, Any]
) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    sme = _token(client, "alpha", "sme@alpha.example.com")
    admin = _token(client, "alpha", "admin@alpha.example.com")
    viewer = _token(client, "alpha", "viewer@alpha.example.com")
    spine, version = _ready_draft(client, creator, people["sme"])
    base = _base(spine["id"], version["id"])
    client.post(f"{base}/submit", headers=creator)
    client.post(f"{base}/approve", headers=sme)
    client.post(f"{base}/publish", headers=admin)
    # A newer draft exists, but the viewer must not learn about it.
    client.post(f"{base}/clone", headers=creator)

    row = next(s for s in client.get(SPINES, headers=viewer).json() if s["id"] == spine["id"])
    assert row["latest_status"] == "PUBLISHED"
    row = next(s for s in client.get(SPINES, headers=creator).json() if s["id"] == spine["id"])
    assert row["latest_status"] == "DRAFT"
