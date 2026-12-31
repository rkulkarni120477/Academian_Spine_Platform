"""URL crawls on the worker and evidence records (Phase E).

Real PostgreSQL on a disposable cluster. Network fetches are replaced with stubs. The SSRF guard
itself is covered in test_crawl_guard.py.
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
    SME,
    TENANT_A,
    TENANT_B,
    VIEWER,
    api,
    headers,
)
from test_tenancy import runtime

from spine_platform.crawl.guard import UnsafeTargetError
from spine_platform.main import create_app
from spine_platform.sources.text import SourceTextError
from spine_platform.worker import process_once

PAGE = (
    b"<html><head><script>secret()</script></head>"
    b"<body><h1>Outcomes</h1><p>Learners compare cluster outcomes.</p></body></html>"
)
PAGE_TEXT = "Outcomes Learners compare cluster outcomes."


def _url_source(client, monkeypatch, page=PAGE):
    def fake_fetch(url, **_):
        from spine_platform.crawl.guard import FetchResult

        return FetchResult(200, url, len(page), 0, content_type="text/html", body=page)

    monkeypatch.setattr("spine_platform.spines.library.fetch_public_https", fake_fetch)
    response = client.post(
        "/api/v1/library/url",
        json={"title": "Outcomes page", "url": "https://example.org/outcomes"},
        headers=headers(CREATOR, TENANT_A),
    )
    assert response.status_code == 201, response.text
    return response.json()


def _text_source(client, body=None):
    body = body or {"title": "Note", "content": "Learners compare cluster outcomes."}
    response = client.post("/api/v1/library/text", json=body, headers=headers(CREATOR, TENANT_A))
    assert response.status_code == 201, response.text
    return response.json()


def _request_crawl(client, source_id, user=CREATOR, tenant=TENANT_A):
    return client.post(
        f"/api/v1/library/{source_id}/crawls",
        json={"focus": ""},
        headers=headers(user, tenant),
    )


def _run_worker(database):
    worker = runtime(database, "test_worker")
    try:
        return process_once(worker, owner="test-worker")
    finally:
        worker.dispose()


def _crawl_rows(database, source_id):
    with database.begin() as c:
        return (
            c.execute(
                sa.text(
                    "SELECT status, content, content_sha256, error FROM crawl_results "
                    "WHERE library_source_id = :s"
                ),
                {"s": source_id},
            )
            .mappings()
            .all()
        )


def test_creator_queues_a_crawl_and_viewer_and_sme_cannot(api, monkeypatch):  # noqa: F811
    client = TestClient(create_app())
    source = _url_source(client, monkeypatch)
    queued = _request_crawl(client, source["id"])
    assert queued.status_code == 202, queued.text
    assert queued.json()["status"] == "QUEUED"
    assert _request_crawl(client, source["id"], user=VIEWER).status_code == 403
    assert _request_crawl(client, source["id"], user=SME).status_code == 403


def test_text_sources_cannot_be_crawled(api):  # noqa: F811
    client = TestClient(create_app())
    source = _text_source(client)
    response = _request_crawl(client, source["id"])
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_INPUT"


def test_worker_records_a_ready_crawl_with_its_hash(api, database, monkeypatch):  # noqa: F811
    client = TestClient(create_app())
    source = _url_source(client, monkeypatch)
    _request_crawl(client, source["id"])
    monkeypatch.setattr("spine_platform.spines.crawl.fetch_public_text", lambda url: PAGE_TEXT)
    assert _run_worker(database) == "SUCCEEDED"

    rows = _crawl_rows(database, uuid.UUID(source["id"]))
    assert len(rows) == 1
    assert rows[0]["status"] == "READY"
    assert rows[0]["content"] == PAGE_TEXT
    assert rows[0]["content_sha256"] == hashlib.sha256(PAGE_TEXT.encode()).hexdigest()

    listed = client.get(f"/api/v1/library/{source['id']}/crawls", headers=headers(SME, TENANT_A))
    assert listed.status_code == 200
    assert [c["status"] for c in listed.json()] == ["READY"]
    assert "content" not in listed.json()[0]
    detail = client.get(
        f"/api/v1/crawls/{listed.json()[0]['id']}", headers=headers(CREATOR, TENANT_A)
    )
    assert detail.status_code == 200
    assert detail.json()["content"] == PAGE_TEXT


def test_failed_fetch_is_recorded_with_a_fixed_error(api, database, monkeypatch):  # noqa: F811
    client = TestClient(create_app())
    source = _url_source(client, monkeypatch)
    _request_crawl(client, source["id"])

    def refuse(url):
        raise SourceTextError("network timeout at 10.0.0.5 while reading")  # never stored

    monkeypatch.setattr("spine_platform.spines.crawl.fetch_public_text", refuse)
    assert _run_worker(database) == "SUCCEEDED"
    rows = _crawl_rows(database, uuid.UUID(source["id"]))
    assert rows[0]["status"] == "FAILED"
    assert rows[0]["content"] is None
    assert rows[0]["error"] == "source could not be read as text"
    assert "10.0.0.5" not in rows[0]["error"]


def test_unsafe_target_is_recorded_as_failed(api, database, monkeypatch):  # noqa: F811
    client = TestClient(create_app())
    source = _url_source(client, monkeypatch)
    _request_crawl(client, source["id"])

    def unsafe(url):
        raise UnsafeTargetError("URL resolves to a private address")

    monkeypatch.setattr("spine_platform.spines.crawl.fetch_public_text", unsafe)
    _run_worker(database)
    rows = _crawl_rows(database, uuid.UUID(source["id"]))
    assert rows[0]["status"] == "FAILED"
    assert rows[0]["error"] == "URL is not permitted by the crawl guard"
    assert "private" not in rows[0]["error"]


def test_other_tenant_cannot_crawl_or_read_crawls(api, database, monkeypatch):  # noqa: F811
    client = TestClient(create_app())
    source = _url_source(client, monkeypatch)
    assert (
        _request_crawl(client, source["id"], user=OTHER_CREATOR, tenant=TENANT_B).status_code == 404
    )
    _request_crawl(client, source["id"])
    monkeypatch.setattr("spine_platform.spines.crawl.fetch_public_text", lambda url: PAGE_TEXT)
    _run_worker(database)
    listed = client.get(
        f"/api/v1/library/{source['id']}/crawls", headers=headers(OTHER_CREATOR, TENANT_B)
    )
    assert listed.status_code == 404
    crawl_id = _crawl_rows_with_ids(database, uuid.UUID(source["id"]))[0]
    other = client.get(f"/api/v1/crawls/{crawl_id}", headers=headers(OTHER_CREATOR, TENANT_B))
    assert other.status_code == 404


def _crawl_rows_with_ids(database, source_id):
    with database.begin() as c:
        return [
            str(r[0])
            for r in c.execute(
                sa.text("SELECT id FROM crawl_results WHERE library_source_id = :s"),
                {"s": source_id},
            )
        ]


def test_verbatim_excerpt_from_source_text_is_accepted(api):  # noqa: F811
    client = TestClient(create_app())
    source = _text_source(client)
    response = client.post(
        f"/api/v1/spines/{DRAFT_SPINE}/evidence",
        json={
            "library_source_id": source["id"],
            "excerpt": "Learners   compare cluster outcomes.",
            "locator": "paragraph 1",
        },
        headers=headers(CREATOR, TENANT_A),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["excerpt"] == "Learners   compare cluster outcomes."
    assert body["crawl_result_id"] is None

    listed = client.get(
        f"/api/v1/spines/{DRAFT_SPINE}/evidence", headers=headers(SME, TENANT_A)
    ).json()
    assert [e["id"] for e in listed] == [body["id"]]


def test_paraphrased_excerpt_is_refused(api):  # noqa: F811
    client = TestClient(create_app())
    source = _text_source(client)
    response = client.post(
        f"/api/v1/spines/{DRAFT_SPINE}/evidence",
        json={"library_source_id": source["id"], "excerpt": "Students compare outcomes"},
        headers=headers(CREATOR, TENANT_A),
    )
    assert response.status_code == 422
    assert "verbatim" in response.json()["error"]["message"]


@pytest.mark.usefixtures("api")
def test_evidence_from_a_crawl_must_match_its_source_and_be_ready(database, monkeypatch):
    client = TestClient(create_app())
    source = _url_source(client, monkeypatch)
    _request_crawl(client, source["id"])
    monkeypatch.setattr("spine_platform.spines.crawl.fetch_public_text", lambda url: PAGE_TEXT)
    _run_worker(database)
    crawl_id = _crawl_rows_with_ids(database, uuid.UUID(source["id"]))[0]

    good = client.post(
        f"/api/v1/spines/{DRAFT_SPINE}/evidence",
        json={
            "library_source_id": source["id"],
            "crawl_result_id": crawl_id,
            "excerpt": "Learners compare cluster outcomes.",
        },
        headers=headers(CREATOR, TENANT_A),
    )
    assert good.status_code == 201, good.text
    assert good.json()["crawl_result_id"] == crawl_id

    other_source = _text_source(client)
    mismatch = client.post(
        f"/api/v1/spines/{DRAFT_SPINE}/evidence",
        json={
            "library_source_id": other_source["id"],
            "crawl_result_id": crawl_id,
            "excerpt": "Learners compare cluster outcomes.",
        },
        headers=headers(CREATOR, TENANT_A),
    )
    assert mismatch.status_code == 422


def test_viewer_cannot_list_evidence_and_sme_cannot_add_it(api):  # noqa: F811
    client = TestClient(create_app())
    source = _text_source(client)
    body = {"library_source_id": source["id"], "excerpt": "Learners compare cluster outcomes."}
    assert (
        client.get(
            f"/api/v1/spines/{DRAFT_SPINE}/evidence", headers=headers(VIEWER, TENANT_A)
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/spines/{DRAFT_SPINE}/evidence", json=body, headers=headers(SME, TENANT_A)
        ).status_code
        == 403
    )


def test_evidence_and_crawls_are_immutable_for_the_api_role(api, database, monkeypatch):  # noqa: F811
    client = TestClient(create_app())
    source = _text_source(client)
    client.post(
        f"/api/v1/spines/{DRAFT_SPINE}/evidence",
        json={"library_source_id": source["id"], "excerpt": "Learners compare cluster outcomes."},
        headers=headers(CREATOR, TENANT_A),
    )
    api_engine = runtime(database, "test_api")
    try:
        for statement in [
            "UPDATE evidence_records SET excerpt = 'changed'",
            "DELETE FROM evidence_records",
            "UPDATE crawl_results SET status = 'FAILED'",
            "DELETE FROM crawl_results",
        ]:
            with pytest.raises(sa.exc.DBAPIError):
                with api_engine.begin() as c:
                    c.execute(sa.text(statement))
    finally:
        api_engine.dispose()
