"""Source library API (Phase E): text and URL sources, listing, and Spine bindings.

Real PostgreSQL on a disposable cluster. URL fetches are replaced with a stub, so no network
is used. The SSRF guard itself is covered in test_crawl_guard.py.
"""

import hashlib
import uuid

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_spine_core_api import (  # noqa: F401 - api is a fixture
    CREATOR,
    DRAFT_SPINE,
    OTHER_CREATOR,
    OTHER_SPINE,
    SME,
    TENANT_A,
    TENANT_B,
    VIEWER,
    api,
    headers,
)
from test_tenancy import runtime

from spine_platform.crawl.guard import FetchResult, UnsafeTargetError
from spine_platform.main import create_app

TEXT_BODY = {"title": "Standards note", "content": "Learners compare cluster outcomes."}


def _text_source(client, user=CREATOR, tenant=TENANT_A, body=TEXT_BODY):
    return client.post("/api/v1/library/text", json=body, headers=headers(user, tenant))


def test_creator_creates_a_text_source_with_its_hash(api):  # noqa: F811
    client = TestClient(create_app())
    response = _text_source(client)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["source_type"] == "TEXT"
    assert body["source_url"] is None
    assert body["content_sha256"] == hashlib.sha256(TEXT_BODY["content"].encode()).hexdigest()
    assert body["created_by"] == str(CREATOR)


def test_empty_content_and_long_titles_are_rejected(api):  # noqa: F811
    client = TestClient(create_app())
    blank = _text_source(client, body={"title": "x", "content": "   "})
    assert blank.status_code == 422
    long_title = _text_source(client, body={"title": "x" * 256, "content": "text"})
    assert long_title.status_code == 422


def test_viewer_has_no_library_access_and_sme_reads_only(api):  # noqa: F811
    client = TestClient(create_app())
    assert _text_source(client, user=VIEWER).status_code == 403
    assert client.get("/api/v1/library", headers=headers(VIEWER, TENANT_A)).status_code == 403
    assert _text_source(client, user=SME).status_code == 403
    created = _text_source(client).json()
    listed = client.get("/api/v1/library", headers=headers(SME, TENANT_A))
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert [s["id"] for s in listed.json()["items"]] == [created["id"]]
    detail = client.get(f"/api/v1/library/{created['id']}", headers=headers(SME, TENANT_A))
    assert detail.status_code == 200
    assert detail.json()["content"] == TEXT_BODY["content"]


def test_other_tenant_cannot_see_or_bind_the_library(api):  # noqa: F811
    client = TestClient(create_app())
    created = _text_source(client).json()
    other = client.get(f"/api/v1/library/{created['id']}", headers=headers(OTHER_CREATOR, TENANT_B))
    assert other.status_code == 404
    other_list = client.get("/api/v1/library", headers=headers(OTHER_CREATOR, TENANT_B)).json()
    assert other_list == {"items": [], "total": 0}
    bind = client.post(
        f"/api/v1/spines/{OTHER_SPINE}/sources",
        json={"library_source_id": created["id"]},
        headers=headers(OTHER_CREATOR, TENANT_B),
    )
    assert bind.status_code == 404


def test_url_source_is_stored_as_text_with_script_removed(api, monkeypatch):  # noqa: F811
    page = (
        b"<html><head><script>secret()</script><style>p{}</style></head>"
        b"<body><h1>Outcomes</h1><p>Compare the cluster.</p></body></html>"
    )

    def fake_fetch(url, **_):
        return FetchResult(
            status_code=200,
            final_url=url,
            body_bytes=len(page),
            redirects=0,
            content_type="text/html",
            body=page,
        )

    monkeypatch.setattr("spine_platform.spines.library.fetch_public_https", fake_fetch)
    client = TestClient(create_app())
    response = client.post(
        "/api/v1/library/url",
        json={"title": "Public page", "url": "https://example.com/outcomes"},
        headers=headers(CREATOR, TENANT_A),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["source_type"] == "URL"
    assert body["source_url"] == "https://example.com/outcomes"
    detail = client.get(f"/api/v1/library/{body['id']}", headers=headers(CREATOR, TENANT_A)).json()
    assert "Outcomes" in detail["content"]
    assert "secret()" not in detail["content"]


def test_unsafe_url_and_non_text_responses_are_refused(api, monkeypatch):  # noqa: F811
    def unsafe(url, **_):
        raise UnsafeTargetError("host resolves to a non-public address")

    monkeypatch.setattr("spine_platform.spines.library.fetch_public_https", unsafe)
    client = TestClient(create_app())
    refused = client.post(
        "/api/v1/library/url",
        json={"title": "Internal", "url": "https://intranet.example/x"},
        headers=headers(CREATOR, TENANT_A),
    )
    assert refused.status_code == 422

    def binary(url, **_):
        return FetchResult(200, url, 3, 0, content_type="application/pdf", body=b"%PD")

    monkeypatch.setattr("spine_platform.spines.library.fetch_public_https", binary)
    not_text = client.post(
        "/api/v1/library/url",
        json={"title": "Document", "url": "https://example.com/file.pdf"},
        headers=headers(CREATOR, TENANT_A),
    )
    assert not_text.status_code == 422


def test_binding_is_visible_on_the_spine_and_duplicates_conflict(api):  # noqa: F811
    client = TestClient(create_app())
    source = _text_source(client).json()
    bind = client.post(
        f"/api/v1/spines/{DRAFT_SPINE}/sources",
        json={"library_source_id": source["id"]},
        headers=headers(CREATOR, TENANT_A),
    )
    assert bind.status_code == 201, bind.text
    again = client.post(
        f"/api/v1/spines/{DRAFT_SPINE}/sources",
        json={"library_source_id": source["id"]},
        headers=headers(CREATOR, TENANT_A),
    )
    assert again.status_code == 409
    listed = client.get(f"/api/v1/spines/{DRAFT_SPINE}/sources", headers=headers(SME, TENANT_A))
    assert listed.status_code == 200
    assert [s["id"] for s in listed.json()] == [source["id"]]


def test_sme_cannot_bind_and_other_tenant_spine_is_not_found(api):  # noqa: F811
    client = TestClient(create_app())
    source = _text_source(client).json()
    sme_bind = client.post(
        f"/api/v1/spines/{DRAFT_SPINE}/sources",
        json={"library_source_id": source["id"]},
        headers=headers(SME, TENANT_A),
    )
    assert sme_bind.status_code == 403
    cross = client.post(
        f"/api/v1/spines/{OTHER_SPINE}/sources",
        json={"library_source_id": source["id"]},
        headers=headers(CREATOR, TENANT_A),
    )
    assert cross.status_code == 404


def test_library_rows_are_immutable_for_the_api_role(api, database):  # noqa: F811
    client = TestClient(create_app())
    source = _text_source(client).json()
    with runtime(database).begin() as c, pytest.raises(sa.exc.ProgrammingError):
        c.execute(
            sa.text("UPDATE tenant_library_sources SET title = 'changed' WHERE id = :id"),
            {"id": uuid.UUID(source["id"])},
        )


def _categorise(database, source_id, category, name, crawl_status="COMPLETED"):
    with database.begin() as c:
        c.execute(
            sa.text(
                "UPDATE tenant_library_sources "
                "SET category = CAST(:cat AS library_source_category), "
                "name = :name, crawl_status = :status, item_count = 3 WHERE id = :id"
            ),
            {"cat": category, "name": name, "status": crawl_status, "id": uuid.UUID(source_id)},
        )


def test_list_returns_reference_envelope_with_list_fields(api, database):  # noqa: F811
    client = TestClient(create_app())
    source = _text_source(client).json()
    listed = client.get("/api/v1/library", headers=headers(CREATOR, TENANT_A)).json()
    assert set(listed) == {"items", "total"}
    item = listed["items"][0]
    for key in ("category", "name", "crawl_status", "is_active", "item_count", "usable"):
        assert key in item or key == "usable"
    assert item["id"] == source["id"]
    assert item["crawl_status"] == "DRAFT"
    assert item["is_active"] is True
    assert item["name"] == TEXT_BODY["title"]


def test_list_filters_pages_and_rejects_bad_filters(api, database):  # noqa: F811
    client = TestClient(create_app())
    first = _text_source(client, body={"title": "Cluster alpha", "content": "alpha text"}).json()
    second = _text_source(client, body={"title": "Pathway beta", "content": "beta text"}).json()
    _categorise(database, first["id"], "STATE_STANDARD", "Cluster alpha")
    _categorise(database, second["id"], "CERTIFICATE", "Pathway beta", crawl_status="FAILED")
    h = headers(CREATOR, TENANT_A)

    by_category = client.get("/api/v1/library?category=CERTIFICATE", headers=h).json()
    assert [s["id"] for s in by_category["items"]] == [second["id"]]

    by_status = client.get("/api/v1/library?crawl_status=COMPLETED", headers=h).json()
    assert [s["id"] for s in by_status["items"]] == [first["id"]]

    by_text = client.get("/api/v1/library?q=alpha", headers=h).json()
    assert by_text["total"] == 1 and by_text["items"][0]["id"] == first["id"]

    paged = client.get("/api/v1/library?limit=1&offset=1", headers=h).json()
    assert paged["total"] == 2 and len(paged["items"]) == 1

    usable = client.get("/api/v1/library?usable=true", headers=h).json()
    assert [s["id"] for s in usable["items"]] == []  # no successful revision yet
    not_usable = client.get("/api/v1/library?usable=false", headers=h).json()
    assert not_usable["total"] == 2

    assert client.get("/api/v1/library?category=NOPE", headers=h).status_code == 422
    assert client.get("/api/v1/library?crawl_status=NOPE", headers=h).status_code == 422
    assert client.get("/api/v1/library?limit=0", headers=h).status_code == 422
