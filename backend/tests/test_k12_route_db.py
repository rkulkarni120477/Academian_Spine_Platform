"""K-12 route against the database: one DRAFT version, extras in k12_fields, fake provider."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.services.spine.contract import FIELD_TO_HEADER
from tests.conftest import PASSWORD, requires_db
from tests.helpers import seed_tenant, seed_user
from tests.test_k12_graph_unit import FakeProvider
from tests.test_spine_api import _token

pytestmark = requires_db

ROWS = [
    {
        "k12_subject": "Networking",
        "usmo": "Identify a network switch",
        "objectives": ["Explain a routing table."],
        "refs": [],
    }
]


@pytest.fixture
def client(clean_db: None, reset_limiter: None) -> Iterator[TestClient]:  # noqa: ARG001
    from app.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def test_route_writes_one_draft_with_k12_fields(
    owner_engine: Any,
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.api.routes import k12

    seed_tenant(owner_engine, "alpha")
    seed_user(
        owner_engine,
        email="admin@alpha.example.com",
        password=PASSWORD,
        tenant_id=_tenant_id(owner_engine, "alpha"),
        role="ADMIN",
    )
    headers = _token(client, "alpha", "admin@alpha.example.com")
    spine = client.post("/api/v1/spines", json={"title": "K12 test"}, headers=headers)
    assert spine.status_code == 201, spine.text
    spine_id = spine.json()["id"]

    provider = FakeProvider(json.dumps({"rows": ROWS}))
    monkeypatch.setattr(k12, "build_provider", lambda settings, purpose: provider)
    response = client.post(
        f"/api/v1/spines/{spine_id}/k12-generation",
        json={"cluster": "Information Technology", "cluster_code": "IT", "pathway": "Networking"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "DRAFT"
    assert body["row_count"] == 1

    with owner_engine.connect() as conn:
        versions = conn.execute(
            text("SELECT status FROM spine_versions WHERE spine_id = :s"), {"s": spine_id}
        ).all()
        rows = conn.execute(
            text("SELECT course_id_national, k12_fields FROM spine_rows WHERE version_id = :v"),
            {"v": body["version_id"]},
        ).all()
    assert [v[0] for v in versions].count("DRAFT") == 1
    assert len(rows) == 1
    course_id, extras = rows[0]
    assert course_id.startswith("K12-IT-")
    assert "usmo_id" in extras and "fields" in extras
    assert len(FIELD_TO_HEADER) == 14


def _tenant_id(engine: Any, slug: str) -> Any:
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT id FROM tenants WHERE slug = :s"), {"s": slug}
        ).scalar_one()
