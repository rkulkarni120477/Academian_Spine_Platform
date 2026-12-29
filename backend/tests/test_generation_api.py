"""Generation routes: authorization is declared on every route, and integration behaviour.

The route-level check runs without a database. The end-to-end test needs the owner and
runtime connection strings and is skipped without them.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.api.deps import authenticated_principal
from app.api.routes import generation, library, spines
from tests.conftest import PASSWORD, requires_db
from tests.helpers import seed_tenant, seed_user
from tests.test_spine_api import _token


def _dependency_calls(route: APIRoute) -> set[Any]:
    found: set[Any] = set()
    stack = list(route.dependant.dependencies)
    while stack:
        dep = stack.pop()
        found.add(dep.call)
        stack.extend(dep.dependencies)
    return found


def test_every_generation_route_requires_an_authenticated_principal() -> None:
    routes = [r for r in generation.router.routes if isinstance(r, APIRoute)]
    assert routes, "generation router has no routes"
    for route in routes:
        assert authenticated_principal in _dependency_calls(route), route.path


@pytest.fixture
def app_client(owner_engine: Any) -> Iterator[TestClient]:  # noqa: ARG001
    """A test-only app with the existing spine and library routers plus generation."""
    app = FastAPI()
    app.include_router(spines.router)
    app.include_router(library.router)
    app.include_router(generation.router)
    with TestClient(app) as client:
        yield client


@requires_db
def test_worker_runs_queued_job_into_draft_version(
    owner_engine: Any, clean_db: None, reset_limiter: None, app_client: TestClient
) -> None:
    from app.db.session import get_session_factory
    from app.services.generation.models import JobStatus
    from app.services.generation.runner import run_job
    from app.workers.generation_worker import process_next
    from tests.test_generation_graph import FakeProvider

    alpha = seed_tenant(owner_engine, "alpha")
    seed_user(
        owner_engine,
        email="creator@alpha.example.com",
        password=PASSWORD,
        tenant_id=alpha,
        role="CREATOR",
    )
    headers = _token(app_client, "alpha", "creator@alpha.example.com")
    source = app_client.post(
        "/api/v1/library/text",
        json={"title": "Pathway", "content": "Firewall configuration. EX-100 objective."},
        headers=headers,
    )
    assert source.status_code == 201, source.text
    spine = app_client.post("/api/v1/spines", json={"title": "Cyber"}, headers=headers)
    assert spine.status_code == 201, spine.text

    queued = app_client.post(
        f"/api/v1/spines/{spine.json()['id']}/generation-jobs",
        json={"library_source_id": source.json()["id"]},
        headers=headers,
    )
    assert queued.status_code == 202, queued.text
    assert queued.json()["status"] == JobStatus.QUEUED

    reply = (
        '[{"Course_ID_National": "CID-1", "Course_Level": "Introductory", '
        '"Blooms_Level": "Apply", "Suggested_Instr_Hours": "5", '
        '"National_Skill_Statement": "Configure a firewall"}]'
    )
    provider = FakeProvider(reply)
    with get_session_factory()() as session:
        assert process_next(session, alpha, provider) is not None

    job = app_client.get(f"/api/v1/generation-jobs/{queued.json()['id']}", headers=headers).json()
    assert job["status"] == "SUCCEEDED"
    assert job["result_version_id"]

    versions = app_client.get(
        f"/api/v1/spines/{spine.json()['id']}/versions", headers=headers
    ).json()
    generated = [v for v in versions if v["id"] == job["result_version_id"]]
    assert generated and generated[0]["status"] == "DRAFT"

    # A second run finds nothing queued and leaves the job untouched.
    with get_session_factory()() as session:
        assert process_next(session, alpha, provider) is None
        again = run_job(session, uuid.UUID(job["id"]), provider)
        assert again.status == JobStatus.SUCCEEDED
