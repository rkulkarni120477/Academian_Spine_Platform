"""K-12 generation HTTP routes: queueing, RBAC, tenant isolation and strict bodies.

Real PostgreSQL on a disposable cluster. The routes only queue work; no model call happens here.
"""

from fastapi.testclient import TestClient
from test_spine_core_api import (  # noqa: F401 - api is a fixture
    CREATOR,
    DRAFT_SPINE,
    OTHER_CREATOR,
    TENANT_A,
    TENANT_B,
    VIEWER,
    api,
    headers,
)

from spine_platform.main import create_app

BODY = {
    "cluster": "Information Technology",
    "cluster_code": "IT",
    "sub_cluster": "Networking",
    "pathway": "Network Support",
    "pathway_code": "NS",
    "sets": [
        {
            "foundation_standards": "Standard A",
            "target_credentials": "Cred A",
            "credential_blueprint": "Blueprint A",
        }
    ],
    "source_links": {},
}


def _queue(client, user=CREATOR, tenant=TENANT_A, body=BODY):
    return client.post(
        f"/api/v1/spines/{DRAFT_SPINE}/k12-generation-jobs",
        headers=headers(user, tenant),
        json=body,
    )


def test_creator_queues_a_k12_job_and_reads_its_status(api):  # noqa: F811
    client = TestClient(create_app())
    queued = _queue(client)
    assert queued.status_code == 202, queued.text
    job = queued.json()
    assert job["status"] == "QUEUED"
    read = client.get(
        f"/api/v1/k12-generation-jobs/{job['job_id']}", headers=headers(CREATOR, TENANT_A)
    )
    assert read.status_code == 200, read.text


def test_viewer_cannot_queue_a_k12_job(api):  # noqa: F811
    client = TestClient(create_app())
    assert _queue(client, user=VIEWER).status_code == 403


def test_other_tenant_cannot_queue_or_read_a_k12_job(api):  # noqa: F811
    client = TestClient(create_app())
    assert _queue(client, user=OTHER_CREATOR, tenant=TENANT_B).status_code == 404
    job_id = _queue(client).json()["job_id"]
    other = client.get(
        f"/api/v1/k12-generation-jobs/{job_id}", headers=headers(OTHER_CREATOR, TENANT_B)
    )
    assert other.status_code == 404


def test_unknown_body_fields_are_refused(api):  # noqa: F811
    client = TestClient(create_app())
    assert _queue(client, body={**BODY, "model_id": "anything"}).status_code == 422
