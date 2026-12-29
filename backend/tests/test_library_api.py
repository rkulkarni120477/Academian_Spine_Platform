"""Integration tests: tenant-shared library, Spine bindings, roles, SSRF refusal through the API."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import PASSWORD, requires_db
from tests.helpers import seed_tenant, seed_user
from tests.test_spine_api import _create_spine, _token

pytestmark = requires_db

LIB = "/api/v1/library"


@pytest.fixture
def client(clean_db: None, reset_limiter: None) -> Iterator[TestClient]:  # noqa: ARG001
    from app.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture
def people(owner_engine: Any) -> None:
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
        email="creator@bravo.example.com",
        password=PASSWORD,
        tenant_id=bravo,
        role="CREATOR",
    )


def test_creator_adds_text_source_and_reads_it_back(client: TestClient, people: None) -> None:  # noqa: ARG001
    headers = _token(client, "alpha", "creator@alpha.example.com")
    resp = client.post(
        f"{LIB}/text", json={"title": "Policy", "content": "Cybersecurity basics."}, headers=headers
    )
    assert resp.status_code == 201, resp.text
    source = resp.json()
    assert source["source_type"] == "TEXT"
    assert len(source["content_sha256"]) == 64

    detail = client.get(f"{LIB}/{source['id']}", headers=headers).json()
    assert detail["content"] == "Cybersecurity basics."


def test_url_to_loopback_is_refused_end_to_end(client: TestClient, people: None) -> None:  # noqa: ARG001
    headers = _token(client, "alpha", "creator@alpha.example.com")
    for url in (
        "http://127.0.0.1/admin",
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data/",
    ):
        resp = client.post(f"{LIB}/url", json={"title": "Probe", "url": url}, headers=headers)
        assert resp.status_code == 422, url


def test_non_http_url_is_refused(client: TestClient, people: None) -> None:  # noqa: ARG001
    headers = _token(client, "alpha", "creator@alpha.example.com")
    resp = client.post(
        f"{LIB}/url", json={"title": "File", "url": "file:///etc/passwd"}, headers=headers
    )
    assert resp.status_code == 422


def test_viewer_cannot_read_or_write_library(client: TestClient, people: None) -> None:  # noqa: ARG001
    creator = _token(client, "alpha", "creator@alpha.example.com")
    created = client.post(
        f"{LIB}/text", json={"title": "Doc", "content": "x"}, headers=creator
    ).json()
    viewer = _token(client, "alpha", "viewer@alpha.example.com")
    assert client.get(LIB, headers=viewer).status_code == 403
    assert client.get(f"{LIB}/{created['id']}", headers=viewer).status_code == 403
    assert (
        client.post(
            f"{LIB}/text", json={"title": "Doc", "content": "x"}, headers=viewer
        ).status_code
        == 403
    )


def test_sme_can_read_but_not_add_library_sources(client: TestClient, people: None) -> None:  # noqa: ARG001
    creator = _token(client, "alpha", "creator@alpha.example.com")
    client.post(f"{LIB}/text", json={"title": "Doc", "content": "x"}, headers=creator)
    sme = _token(client, "alpha", "sme@alpha.example.com")
    assert client.get(LIB, headers=sme).status_code == 200
    assert (
        client.post(f"{LIB}/text", json={"title": "Doc", "content": "x"}, headers=sme).status_code
        == 403
    )


def test_library_is_tenant_shared_only(client: TestClient, people: None) -> None:  # noqa: ARG001
    alpha = _token(client, "alpha", "creator@alpha.example.com")
    created = client.post(
        f"{LIB}/text", json={"title": "Private", "content": "alpha only"}, headers=alpha
    ).json()
    bravo = _token(client, "bravo", "creator@bravo.example.com")
    assert all(item["id"] != created["id"] for item in client.get(LIB, headers=bravo).json())
    assert client.get(f"{LIB}/{created['id']}", headers=bravo).status_code == 404


def test_bind_source_to_spine_and_list_it(client: TestClient, people: None) -> None:  # noqa: ARG001
    creator = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, creator)
    source = client.post(
        f"{LIB}/text", json={"title": "Standard", "content": "text"}, headers=creator
    ).json()

    bind = client.post(
        f"/api/v1/spines/{spine['id']}/sources",
        json={"library_source_id": source["id"]},
        headers=creator,
    )
    assert bind.status_code == 201, bind.text
    again = client.post(
        f"/api/v1/spines/{spine['id']}/sources",
        json={"library_source_id": source["id"]},
        headers=creator,
    )
    assert again.status_code == 409

    listed = client.get(f"/api/v1/spines/{spine['id']}/sources", headers=creator).json()
    assert [s["id"] for s in listed] == [source["id"]]


def test_other_tenant_cannot_bind_source_to_my_spine(client: TestClient, people: None) -> None:  # noqa: ARG001
    alpha = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, alpha)
    bravo = _token(client, "bravo", "creator@bravo.example.com")
    source = client.post(
        f"{LIB}/text", json={"title": "Bravo doc", "content": "text"}, headers=bravo
    ).json()
    resp = client.post(
        f"/api/v1/spines/{spine['id']}/sources",
        json={"library_source_id": source["id"]},
        headers=alpha,
    )
    assert resp.status_code == 404  # the library entry is invisible to alpha


def test_library_routes_require_authentication(client: TestClient, people: None) -> None:  # noqa: ARG001
    assert client.get(LIB).status_code == 401
    assert client.post(f"{LIB}/text", json={"title": "x", "content": "y"}).status_code == 401
