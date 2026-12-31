"""Generation (Phase E): API request, worker run, and job read on real PostgreSQL.

A fake provider replaces the model. The default provider is checked to fail closed.
"""

import json
import uuid

import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_spine_core_api import (  # noqa: F401 - api is a fixture
    CREATOR,
    DRAFT_SPINE,
    DRAFT_VERSION,
    OTHER_CREATOR,
    OTHER_SPINE,
    PUBLISHED_SPINE,
    PUBLISHED_VERSION,
    SME,
    TENANT_A,
    TENANT_B,
    VIEWER,
    api,
    headers,
)
from test_tenancy import runtime

from spine_platform.generation.pipeline import UnconfiguredProvider
from spine_platform.main import create_app
from spine_platform.worker import process_once

SOURCE_TEXT = "Learners compare cluster outcomes. The exam objective is EXAM-100."


class FakeProvider:
    def __init__(self, reply: str | None = None, error: Exception | None = None):
        self.reply = reply
        self.error = error
        self.calls = 0

    def complete(self, *, system, user):  # noqa: ARG002
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.reply


def _reply():
    rows = [
        {
            "Course_ID_National": "GEN-1",
            "National_Skill_Statement": "Compare clusters",
            "Suggested_Instr_Hours": "12",
            "Exam_Objective_ID": "EXAM-999",  # not in source: cleared, row kept
        },
        {"Course_ID_National": "GEN-2", "Course_Level": "Not a level"},  # dropped
        {"Course_ID_National": "GEN-1", "National_Skill_Statement": "duplicate"},  # dropped
        {"Course_ID_National": "GEN-4", "Suggested_Instr_Hours": "5000"},  # dropped
    ]
    return "Result: " + json.dumps(rows)


def _library_source(client, user=CREATOR, tenant=TENANT_A):
    response = client.post(
        "/api/v1/library/text",
        json={"title": "Outcomes", "content": SOURCE_TEXT},
        headers=headers(user, tenant),
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _request(client, spine, source_id, user=CREATOR, tenant=TENANT_A):
    return client.post(
        f"/api/v1/spines/{spine}/generation-jobs",
        json={"library_source_id": source_id},
        headers=headers(user, tenant),
    )


def _run_worker(database, provider):
    worker = runtime(database, "test_worker")
    try:
        return process_once(worker, owner="test-worker", provider=provider)
    finally:
        worker.dispose()


def _versions(database, spine):
    with database.begin() as c:
        return (
            c.execute(
                sa.text(
                    "SELECT version_number, status::text AS status, id FROM spine_versions "
                    "WHERE spine_id = :s ORDER BY version_number"
                ),
                {"s": spine},
            )
            .mappings()
            .all()
        )


def _row_count(database, version):
    with database.begin() as c:
        return c.execute(
            sa.text("SELECT count(*) FROM spine_rows WHERE spine_version_id = :v"), {"v": version}
        ).scalar_one()


def test_creator_queues_generation_and_viewer_and_sme_cannot(api):  # noqa: F811
    client = TestClient(create_app())
    source = _library_source(client)
    queued = _request(client, DRAFT_SPINE, source)
    assert queued.status_code == 202, queued.text
    assert queued.json()["status"] == "QUEUED"
    assert _request(client, DRAFT_SPINE, source, user=VIEWER).status_code == 403
    assert _request(client, DRAFT_SPINE, source, user=SME).status_code == 403


def test_other_tenant_cannot_request_generation(api):  # noqa: F811
    client = TestClient(create_app())
    source = _library_source(client)
    response = _request(client, OTHER_SPINE, source, user=OTHER_CREATOR, tenant=TENANT_B)
    assert response.status_code == 404
    response = _request(client, OTHER_SPINE, source)
    assert response.status_code == 404


def test_worker_creates_a_new_draft_version_and_keeps_existing_content(api, database):  # noqa: F811
    client = TestClient(create_app())
    source = _library_source(client)
    job = _request(client, DRAFT_SPINE, source).json()["job_id"]

    provider = FakeProvider(reply=_reply())
    assert _run_worker(database, provider) == "SUCCEEDED"
    assert provider.calls == 1

    versions = _versions(database, DRAFT_SPINE)
    assert [v["version_number"] for v in versions] == [1, 2]
    assert versions[1]["status"] == "DRAFT"
    assert _row_count(database, versions[1]["id"]) == 1
    assert _row_count(database, DRAFT_VERSION) == 1  # original draft untouched

    with database.begin() as c:
        exam = c.execute(
            sa.text("SELECT exam_objective_id FROM spine_rows WHERE spine_version_id = :v"),
            {"v": versions[1]["id"]},
        ).scalar_one()
    assert exam == ""  # identifier absent from the source was cleared

    status = client.get(f"/api/v1/generation-jobs/{job}", headers=headers(CREATOR, TENANT_A))
    assert status.status_code == 200
    body = status.json()
    assert body["status"] == "SUCCEEDED"
    assert body["result"]["row_count"] == 1
    assert body["result"]["dropped_count"] == 3
    assert body["result"]["version_id"] == str(versions[1]["id"])


def test_approved_or_published_spines_are_not_overwritten(api, database):  # noqa: F811
    client = TestClient(create_app())
    source = _library_source(client)
    _request(client, PUBLISHED_SPINE, source)
    assert _run_worker(database, FakeProvider(reply=_reply())) == "SUCCEEDED"
    assert _row_count(database, PUBLISHED_VERSION) == 0
    published = [v for v in _versions(database, PUBLISHED_SPINE) if v["status"] == "PUBLISHED"]
    assert len(published) == 1


def test_job_status_is_visible_to_the_requester_and_admins_only(api, database):  # noqa: F811
    client = TestClient(create_app())
    source = _library_source(client)
    job = _request(client, DRAFT_SPINE, source).json()["job_id"]
    assert (
        client.get(f"/api/v1/generation-jobs/{job}", headers=headers(SME, TENANT_A)).status_code
        == 404
    )
    assert (
        client.get(f"/api/v1/generation-jobs/{job}", headers=headers(VIEWER, TENANT_A)).status_code
        == 404
    )
    missing = client.get(
        f"/api/v1/generation-jobs/{uuid.uuid4()}", headers=headers(CREATOR, TENANT_A)
    )
    assert missing.status_code == 404


def test_provider_failure_is_retried_with_a_sanitised_error(api, database):  # noqa: F811
    client = TestClient(create_app())
    source = _library_source(client)
    job = _request(client, DRAFT_SPINE, source).json()["job_id"]
    assert (
        _run_worker(database, FakeProvider(error=RuntimeError("secret token abc123"))) == "QUEUED"
    )
    with database.begin() as c:
        last_error = c.execute(
            sa.text("SELECT last_error FROM job_queue WHERE id = :id"), {"id": uuid.UUID(job)}
        ).scalar_one()
    assert "abc123" not in (last_error or "")
    assert len(_versions(database, DRAFT_SPINE)) == 1


def test_default_provider_fails_closed_without_writing(api, database):  # noqa: F811
    client = TestClient(create_app())
    source = _library_source(client)
    _request(client, DRAFT_SPINE, source)
    assert _run_worker(database, None) != "SUCCEEDED"
    assert len(_versions(database, DRAFT_SPINE)) == 1
    _ = UnconfiguredProvider


def test_worker_cannot_change_rows_or_version_status(api, database):  # noqa: F811
    import pytest

    worker = runtime(database, "test_worker")
    try:
        with worker.begin() as c, pytest.raises(sa.exc.DBAPIError):
            c.execute(sa.text("UPDATE spine_rows SET national_skill_statement = 'x'"))
        with worker.begin() as c, pytest.raises(sa.exc.DBAPIError):
            c.execute(sa.text("UPDATE spine_versions SET status = 'APPROVED'"))
    finally:
        worker.dispose()
