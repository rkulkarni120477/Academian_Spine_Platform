"""Agent proposal approvals (Phase E): list, exact-change approval, roles and tenant isolation."""

import uuid

from fastapi.testclient import TestClient
from test_spine_core_api import (  # noqa: F401 - api is a fixture
    CREATOR,
    DRAFT_SPINE,
    DRAFT_VERSION,
    OTHER_CREATOR,
    SME,
    TENANT_A,
    TENANT_B,
    VIEWER,
    api,
    headers,
)
from test_tenancy import runtime

from spine_platform.agents import governance
from spine_platform.main import create_app


def _change(**extra):
    base = {
        "spine_id": str(DRAFT_SPINE),
        "version_id": str(DRAFT_VERSION),
        "summary": "Tighten hours on one row",
    }
    base.update(extra)
    return base


def _propose(database, change):
    worker = runtime(database, "test_worker")
    try:
        ref = governance.propose(
            worker,
            tenant_id=TENANT_A,
            agent_name="generation",
            action="UPDATE_ROWS",
            resource_type="spine_version",
            resource_id=str(DRAFT_VERSION),
            expected_revision=0,
            change=change,
        )
    finally:
        worker.dispose()
    return ref


def _human_env(monkeypatch, database):
    monkeypatch.setenv(
        "SPINE_HUMAN_DATABASE_URL",
        runtime(database, "test_human").url.render_as_string(hide_password=False),
    )


def test_creator_lists_pending_proposals_for_owned_spines(api, database):  # noqa: F811
    ref = _propose(database, _change())
    client = TestClient(create_app())
    response = client.get("/api/v1/approvals", headers=headers(CREATOR, TENANT_A))
    assert response.status_code == 200, response.text
    items = response.json()
    assert [i["proposal_id"] for i in items] == [str(ref.id)]
    assert items[0]["status"] == "PENDING"
    assert items[0]["proposal_hash"] == ref.proposal_hash


def test_status_filter_and_other_tenants_see_nothing(api, database):  # noqa: F811
    _propose(database, _change())
    client = TestClient(create_app())
    assert (
        client.get("/api/v1/approvals?status=APPROVED", headers=headers(CREATOR, TENANT_A)).json()
        == []
    )
    assert client.get("/api/v1/approvals", headers=headers(OTHER_CREATOR, TENANT_B)).json() == []


def test_viewer_and_sme_cannot_read_or_decide(api, database, monkeypatch):  # noqa: F811
    _human_env(monkeypatch, database)
    ref = _propose(database, _change())
    client = TestClient(create_app())
    assert client.get("/api/v1/approvals", headers=headers(VIEWER, TENANT_A)).status_code == 403
    assert client.get("/api/v1/approvals", headers=headers(SME, TENANT_A)).status_code == 403
    decide = client.post(
        f"/api/v1/approvals/{ref.id}/approve",
        json={"change": _change()},
        headers=headers(SME, TENANT_A),
    )
    assert decide.status_code == 403


def test_approving_the_exact_change_records_an_approval(api, database, monkeypatch):  # noqa: F811
    _human_env(monkeypatch, database)
    change = _change()
    ref = _propose(database, change)
    client = TestClient(create_app())
    response = client.post(
        f"/api/v1/approvals/{ref.id}/approve",
        json={"change": change},
        headers=headers(CREATOR, TENANT_A),
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "APPROVED"
    listed = client.get("/api/v1/approvals?status=APPROVED", headers=headers(CREATOR, TENANT_A))
    assert [i["proposal_id"] for i in listed.json()] == [str(ref.id)]


def test_a_changed_change_is_refused_and_nothing_is_approved(api, database, monkeypatch):  # noqa: F811
    _human_env(monkeypatch, database)
    ref = _propose(database, _change())
    client = TestClient(create_app())
    response = client.post(
        f"/api/v1/approvals/{ref.id}/approve",
        json={"change": _change(summary="something else")},
        headers=headers(CREATOR, TENANT_A),
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "APPROVAL_MISMATCH"
    assert client.get("/api/v1/approvals?status=PENDING", headers=headers(CREATOR, TENANT_A)).json()


def test_a_proposal_can_be_approved_only_once(api, database, monkeypatch):  # noqa: F811
    _human_env(monkeypatch, database)
    change = _change()
    ref = _propose(database, change)
    client = TestClient(create_app())
    first = client.post(
        f"/api/v1/approvals/{ref.id}/approve",
        json={"change": change},
        headers=headers(CREATOR, TENANT_A),
    )
    assert first.status_code == 200
    second = client.post(
        f"/api/v1/approvals/{ref.id}/approve",
        json={"change": change},
        headers=headers(CREATOR, TENANT_A),
    )
    assert second.status_code == 409


def test_other_tenant_cannot_approve_and_unknown_ids_are_not_found(api, database, monkeypatch):  # noqa: F811
    _human_env(monkeypatch, database)
    change = _change()
    ref = _propose(database, change)
    client = TestClient(create_app())
    cross = client.post(
        f"/api/v1/approvals/{ref.id}/approve",
        json={"change": change},
        headers=headers(OTHER_CREATOR, TENANT_B),
    )
    assert cross.status_code == 404
    missing = client.post(
        f"/api/v1/approvals/{uuid.uuid4()}/approve",
        json={"change": change},
        headers=headers(CREATOR, TENANT_A),
    )
    assert missing.status_code == 404
