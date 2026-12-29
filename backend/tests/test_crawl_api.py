"""Integration tests: crawl, evidence, roles, tenant isolation. Fake fetch only; no network.

Skipped without ACADEMIAN_TEST_DATABASE_URL and ACADEMIAN_TEST_OWNER_URL.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.url_guard import FetchError, UnsafeUrlError
from tests.conftest import PASSWORD, requires_db
from tests.helpers import seed_tenant, seed_user
from tests.test_spine_api import _create_spine, _token

pytestmark = requires_db

CRAWL_PAGE = "https://standards.example.org/pathway/cyber"
PAGES: dict[str, str] = {
    CRAWL_PAGE: "Cybersecurity pathway overview.\nStudents learn network security basics."
}


def _fake_fetch(url: str) -> str:
    if url.startswith("http://127.0.0.1"):
        raise UnsafeUrlError("host resolves to a non-public address")
    if url not in PAGES:
        raise FetchError("source could not be fetched")
    return PAGES[url]


@pytest.fixture
def client(clean_db: None, reset_limiter: None) -> Iterator[TestClient]:  # noqa: ARG001
    from app.api.routes.crawl import get_page_fetch
    from app.main import create_app

    app = create_app()
    app.dependency_overrides[get_page_fetch] = lambda: _fake_fetch
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def people(owner_engine: Any) -> dict[str, uuid.UUID]:
    alpha = seed_tenant(owner_engine, "alpha")
    bravo = seed_tenant(owner_engine, "bravo")
    creator = seed_user(
        owner_engine,
        email="creator@alpha.example.com",
        password=PASSWORD,
        tenant_id=alpha,
        role="CREATOR",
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
        email="creator@bravo.example.com",
        password=PASSWORD,
        tenant_id=bravo,
        role="CREATOR",
    )
    return {"alpha": alpha, "bravo": bravo, "creator": creator}


def _url_source(owner_engine: Any, tenant_id: uuid.UUID, user_id: uuid.UUID, url: str) -> str:
    source_id = uuid.uuid4()
    with owner_engine.begin() as conn:
        conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant_id)})
        conn.execute(
            text(
                "INSERT INTO library_sources (id, tenant_id, title, source_type, source_url, "
                "content, content_sha256, created_by) VALUES (:id, :tenant, 'Cyber page', "
                "CAST('URL' AS source_type), :url, 'seed', :sha, :user)"
            ),
            {
                "id": source_id,
                "tenant": tenant_id,
                "url": url,
                "sha": "0" * 64,
                "user": user_id,
            },
        )
    return str(source_id)


def test_creator_crawls_url_source_and_result_is_ready(
    client: TestClient, owner_engine: Any, people: dict[str, uuid.UUID]
) -> None:
    source = _url_source(owner_engine, people["alpha"], people["creator"], CRAWL_PAGE)
    headers = _token(client, "alpha", "creator@alpha.example.com")
    resp = client.post(f"/api/v1/library/{source}/crawls", json={}, headers=headers)
    assert resp.status_code == 201, resp.text
    result = resp.json()
    assert result["status"] == "READY"
    assert result["content_chars"] > 0
    detail = client.get(f"/api/v1/crawls/{result['id']}", headers=headers).json()
    assert "network security basics" in detail["content"]


def test_unsafe_url_is_recorded_as_failed_without_content(
    client: TestClient, owner_engine: Any, people: dict[str, uuid.UUID]
) -> None:
    source = _url_source(owner_engine, people["alpha"], people["creator"], "http://127.0.0.1/admin")
    headers = _token(client, "alpha", "creator@alpha.example.com")
    resp = client.post(f"/api/v1/library/{source}/crawls", json={}, headers=headers)
    assert resp.status_code == 201, resp.text
    assert resp.json()["status"] == "FAILED"
    assert resp.json()["content_chars"] == 0


def test_viewer_cannot_crawl_or_list_evidence(
    client: TestClient, owner_engine: Any, people: dict[str, uuid.UUID]
) -> None:
    source = _url_source(owner_engine, people["alpha"], people["creator"], CRAWL_PAGE)
    creator = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, creator)
    viewer = _token(client, "alpha", "viewer@alpha.example.com")
    assert (
        client.post(f"/api/v1/library/{source}/crawls", json={}, headers=viewer).status_code == 403
    )
    assert client.get(f"/api/v1/spines/{spine['id']}/evidence", headers=viewer).status_code == 403


def test_evidence_requires_verbatim_excerpt_from_the_crawl(
    client: TestClient, owner_engine: Any, people: dict[str, uuid.UUID]
) -> None:
    source = _url_source(owner_engine, people["alpha"], people["creator"], CRAWL_PAGE)
    headers = _token(client, "alpha", "creator@alpha.example.com")
    crawl = client.post(f"/api/v1/library/{source}/crawls", json={}, headers=headers).json()
    spine = _create_spine(client, headers)
    base = f"/api/v1/spines/{spine['id']}/evidence"

    refused = client.post(
        base,
        json={
            "library_source_id": source,
            "crawl_result_id": crawl["id"],
            "excerpt": "not in page",
        },
        headers=headers,
    )
    assert refused.status_code == 422

    accepted = client.post(
        base,
        json={
            "library_source_id": source,
            "crawl_result_id": crawl["id"],
            "excerpt": "Students learn network security basics.",
            "locator": "paragraph 2",
        },
        headers=headers,
    )
    assert accepted.status_code == 201, accepted.text
    listed = client.get(base, headers=headers).json()
    assert [row["excerpt"] for row in listed] == ["Students learn network security basics."]


def test_other_tenant_cannot_crawl_or_read_alpha_crawls(
    client: TestClient, owner_engine: Any, people: dict[str, uuid.UUID]
) -> None:
    source = _url_source(owner_engine, people["alpha"], people["creator"], CRAWL_PAGE)
    alpha = _token(client, "alpha", "creator@alpha.example.com")
    crawl = client.post(f"/api/v1/library/{source}/crawls", json={}, headers=alpha).json()
    bravo = _token(client, "bravo", "creator@bravo.example.com")
    assert (
        client.post(f"/api/v1/library/{source}/crawls", json={}, headers=bravo).status_code == 404
    )
    assert client.get(f"/api/v1/crawls/{crawl['id']}", headers=bravo).status_code == 404
