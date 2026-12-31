"""USMO registry, concept proposals and human decisions (Phase E, reference model).

Real PostgreSQL on a disposable cluster. The decision route runs on the human-approver role.
"""

import uuid

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_reviews_api import ADMIN, _add_user  # noqa: F401 - helper and admin id
from test_spine_authoring_api import NEW_ROW, _base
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

from spine_platform.main import create_app

OTHER_SME = uuid.UUID("60000000-0000-4000-8000-0000000000c1")

CSV_ENTRIES = (
    "usmo_id,title,description,k12_subject_code\n"
    "USMO-1,Cluster reasoning,Reason about clusters,MATH\n"
    "USMO-2,Systems thinking,Think in systems,\n"
)
JSONL_ENTRIES = '{"usmo_id": "USMO-9", "title": "Modelling"}\n'


@pytest.fixture(autouse=True)
def _admin_member(api, database):  # noqa: F811 - api seeds the tenants and creator users
    _add_user(database, ADMIN, "admin@local.invalid", "ADMIN", TENANT_A)


def _import(client, user=ADMIN, tenant=TENANT_A, content=CSV_ENTRIES, fmt="csv"):
    return client.post(
        "/api/v1/usmo/entries/import",
        json={"format": fmt, "content": content},
        headers=headers(user, tenant),
    )


def _env(monkeypatch, database):
    monkeypatch.setenv(
        "SPINE_HUMAN_DATABASE_URL",
        runtime(database, "test_human").url.render_as_string(hide_password=False),
    )


def _spine_row(client):
    created = client.post(
        f"{_base(DRAFT_SPINE, DRAFT_VERSION)}/rows",
        json={"fields": NEW_ROW},
        headers=headers(CREATOR, TENANT_A),
    )
    assert created.status_code == 201, created.text
    return created.json()["id"]


def _entry_id(client, usmo_id="USMO-1"):
    listed = client.get("/api/v1/usmo/entries", headers=headers(CREATOR, TENANT_A)).json()
    return next(e["id"] for e in listed if e["usmo_id"] == usmo_id)


def _propose(client, row, entry, user=CREATOR, tenant=TENANT_A, label="Cluster reasoning"):
    return client.post(
        "/api/v1/usmo/concepts",
        json={"spine_row_id": row, "usmo_entry_id": entry, "label": label},
        headers=headers(user, tenant),
    )


def _decide(client, concept_id, decision, user=SME, tenant=TENANT_A):
    return client.post(
        f"/api/v1/usmo/concepts/{concept_id}/decision",
        json={"decision": decision},
        headers=headers(user, tenant),
    )


def test_only_an_admin_imports_entries_and_duplicates_are_refused(api):  # noqa: F811
    client = TestClient(create_app())
    assert _import(client, user=CREATOR).status_code == 403
    assert _import(client, user=SME).status_code == 403
    created = _import(client)
    assert created.status_code == 201, created.text
    assert {e["usmo_id"] for e in created.json()} == {"USMO-1", "USMO-2"}
    again = _import(client, content="usmo_id,title\nUSMO-2,Changed\n")
    assert again.status_code == 422
    assert "already registered" in again.json()["error"]["message"]


def test_bad_files_are_refused_with_a_safe_message(api):  # noqa: F811
    client = TestClient(create_app())
    missing_header = _import(client, content="usmo_id,description\nUSMO-3,x\n")
    assert missing_header.status_code == 422
    assert "title" in missing_header.json()["error"]["message"]
    duplicate = _import(client, content="usmo_id,title\nUSMO-4,A\nUSMO-4,B\n")
    assert duplicate.status_code == 422
    unsupported = _import(client, content="x", fmt="xml")
    assert unsupported.status_code == 422
    jsonl = _import(client, content=JSONL_ENTRIES, fmt="jsonl")
    assert jsonl.status_code == 201, jsonl.text


def test_creators_and_sme_read_the_registry_but_viewers_do_not(api):  # noqa: F811
    client = TestClient(create_app())
    _import(client)
    assert client.get("/api/v1/usmo/entries", headers=headers(SME, TENANT_A)).status_code == 200
    assert client.get("/api/v1/usmo/entries", headers=headers(CREATOR, TENANT_A)).status_code == 200
    assert client.get("/api/v1/usmo/entries", headers=headers(VIEWER, TENANT_A)).status_code == 403


def test_creator_proposes_a_concept_that_starts_proposed(api):  # noqa: F811
    client = TestClient(create_app())
    _import(client)
    row = _spine_row(client)
    response = _propose(client, row, _entry_id(client))
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "PROPOSED"


def test_sme_and_viewer_cannot_propose_and_creator_cannot_decide(api, monkeypatch, database):  # noqa: F811
    _env(monkeypatch, database)
    client = TestClient(create_app())
    _import(client)
    row = _spine_row(client)
    entry = _entry_id(client)
    assert _propose(client, row, entry, user=SME).status_code == 403
    assert _propose(client, row, entry, user=VIEWER).status_code == 403
    concept = _propose(client, row, entry).json()["id"]
    assert _decide(client, concept, "APPROVE", user=CREATOR).status_code == 403


def test_human_decision_is_recorded_once_and_cannot_be_changed(api, monkeypatch, database):  # noqa: F811
    _env(monkeypatch, database)
    client = TestClient(create_app())
    _import(client)
    row = _spine_row(client)
    concept = _propose(client, row, _entry_id(client)).json()["id"]

    approved = _decide(client, concept, "APPROVE")
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    again = _decide(client, concept, "REJECT")
    assert again.status_code == 422
    assert "PROPOSED" in again.json()["error"]["message"]
    with database.begin() as c:
        status, decided_by = c.execute(
            sa.text("SELECT status, decided_by FROM concepts WHERE id = :id"), {"id": concept}
        ).one()
    assert status == "APPROVED"
    assert decided_by == SME


def test_reject_path_records_rejected(api, monkeypatch, database):  # noqa: F811
    _env(monkeypatch, database)
    client = TestClient(create_app())
    _import(client)
    row = _spine_row(client)
    concept = _propose(client, row, _entry_id(client)).json()["id"]
    assert _decide(client, concept, "REJECT").json()["status"] == "REJECTED"


def test_other_tenant_cannot_see_entries_or_propose_against_this_tenant(api, monkeypatch, database):  # noqa: F811
    _env(monkeypatch, database)
    client = TestClient(create_app())
    _import(client)
    row = _spine_row(client)
    entry = _entry_id(client)
    assert client.get("/api/v1/usmo/entries", headers=headers(OTHER_CREATOR, TENANT_B)).json() == []
    other = _propose(client, row, entry, user=OTHER_CREATOR, tenant=TENANT_B)
    assert other.status_code == 404
    concept = _propose(client, row, entry).json()["id"]
    _add_user(database, OTHER_SME, "other-sme@local.invalid", "SME_REVIEWER", TENANT_B)
    other_decision = _decide(client, concept, "APPROVE", user=OTHER_SME, tenant=TENANT_B)
    assert other_decision.status_code == 404
    with database.begin() as c:
        status = c.execute(
            sa.text("SELECT status FROM concepts WHERE id = :id"), {"id": concept}
        ).scalar_one()
    assert status == "PROPOSED"


def test_registry_and_concept_rows_are_protected_from_the_api_role(api, database):  # noqa: F811
    client = TestClient(create_app())
    _import(client)
    row = _spine_row(client)
    _propose(client, row, _entry_id(client))
    api_engine = runtime(database, "test_api")
    try:
        for statement in [
            "UPDATE usmo_entries SET title = 'changed'",
            "DELETE FROM usmo_entries",
            "UPDATE concepts SET status = 'APPROVED'",
            "DELETE FROM concepts",
        ]:
            with pytest.raises(sa.exc.DBAPIError):
                with api_engine.begin() as c:
                    c.execute(sa.text(statement))
    finally:
        api_engine.dispose()
