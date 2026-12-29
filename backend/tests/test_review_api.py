"""Integration tests: SME review, human-only approval and publication, viewer access."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import PASSWORD, requires_db
from tests.helpers import seed_tenant, seed_user
from tests.test_spine_api import _create_spine, _first_version, _row_payload, _token

pytestmark = requires_db

SPINES = "/api/v1/spines"


@pytest.fixture
def client(clean_db: None, reset_limiter: None) -> Iterator[TestClient]:  # noqa: ARG001
    from app.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture
def people(owner_engine: Any) -> dict[str, Any]:
    alpha = seed_tenant(owner_engine, "alpha")
    bravo = seed_tenant(owner_engine, "bravo")
    ids = {
        "creator": seed_user(
            owner_engine,
            email="creator@alpha.example.com",
            password=PASSWORD,
            tenant_id=alpha,
            role="CREATOR",
        ),
        "sme": seed_user(
            owner_engine,
            email="sme@alpha.example.com",
            password=PASSWORD,
            tenant_id=alpha,
            role="SME_REVIEWER",
        ),
        "sme2": seed_user(
            owner_engine,
            email="sme2@alpha.example.com",
            password=PASSWORD,
            tenant_id=alpha,
            role="SME_REVIEWER",
        ),
        "viewer": seed_user(
            owner_engine,
            email="viewer@alpha.example.com",
            password=PASSWORD,
            tenant_id=alpha,
            role="VIEWER",
        ),
        "admin": seed_user(
            owner_engine,
            email="admin@alpha.example.com",
            password=PASSWORD,
            tenant_id=alpha,
            role="ADMIN",
        ),
        "bravo_creator": seed_user(
            owner_engine,
            email="creator@bravo.example.com",
            password=PASSWORD,
            tenant_id=bravo,
            role="CREATOR",
        ),
    }
    ids["alpha"] = alpha
    ids["bravo"] = bravo
    return ids


def _base(spine_id: str, version_id: str) -> str:
    return f"{SPINES}/{spine_id}/versions/{version_id}"


def _ready_draft(
    client: TestClient, creator: dict[str, str], sme_id: Any
) -> tuple[dict[str, Any], dict[str, Any]]:
    spine = _create_spine(client, creator)
    version = _first_version(client, creator, spine["id"])
    client.post(
        f"{_base(spine['id'], version['id'])}/rows",
        json={"fields": _row_payload("R-1")},
        headers=creator,
    )
    resp = client.post(
        f"{_base(spine['id'], version['id'])}/assign-sme",
        json={"sme_user_id": str(sme_id)},
        headers=creator,
    )
    assert resp.status_code == 200, resp.text
    return spine, version


def test_full_review_then_publish_path(client: TestClient, people: dict[str, Any]) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    sme = _token(client, "alpha", "sme@alpha.example.com")
    viewer = _token(client, "alpha", "viewer@alpha.example.com")
    spine, version = _ready_draft(client, creator, people["sme"])
    base = _base(spine["id"], version["id"])

    assert client.post(f"{base}/submit", headers=creator).json()["status"] == "IN_REVIEW"
    # Editing is locked while in review.
    row_id = client.get(f"{base}/rows", headers=creator).json()[0]["id"]
    locked = client.patch(
        f"{base}/rows/{row_id}",
        json={"content_revision": 1, "fields": {"Suggested_Instr_Hours": "9"}},
        headers=creator,
    )
    assert locked.status_code == 409

    changes = client.post(
        f"{base}/request-changes", json={"comment": "Tighten the statement."}, headers=sme
    )
    assert changes.json()["status"] == "CHANGES_REQUESTED"

    # Creator edits, then resubmits.
    client.patch(
        f"{base}/rows/{row_id}",
        json={"content_revision": 1, "fields": {"Suggested_Instr_Hours": "11"}},
        headers=creator,
    )
    assert client.post(f"{base}/submit", headers=creator).json()["status"] == "IN_REVIEW"

    approved = client.post(f"{base}/approve", headers=sme).json()
    assert approved["status"] == "APPROVED"

    # Viewer cannot see anything before publication.
    assert client.get(f"{SPINES}/{spine['id']}", headers=viewer).status_code == 404

    published = client.post(f"{base}/publish", headers=creator).json()
    assert published["status"] == "PUBLISHED"

    assert client.get(f"{SPINES}/{spine['id']}", headers=viewer).status_code == 200
    viewer_versions = client.get(f"{SPINES}/{spine['id']}/versions", headers=viewer).json()
    assert [v["status"] for v in viewer_versions] == ["PUBLISHED"]
    viewer_rows = client.get(f"{base}/rows", headers=viewer).json()
    assert viewer_rows[0]["fields"]["Suggested_Instr_Hours"] == "11"


def test_approval_is_human_and_restricted_to_assigned_sme(
    client: TestClient, people: dict[str, Any]
) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    other_sme = _token(client, "alpha", "sme2@alpha.example.com")
    admin = _token(client, "alpha", "admin@alpha.example.com")
    spine, version = _ready_draft(client, creator, people["sme"])
    base = _base(spine["id"], version["id"])
    client.post(f"{base}/submit", headers=creator)

    assert client.post(f"{base}/approve", headers=other_sme).status_code == 403
    assert client.post(f"{base}/approve", headers=creator).status_code == 403
    assert client.post(f"{base}/approve", headers=admin).status_code == 403


def test_publish_requires_prior_approval(client: TestClient, people: dict[str, Any]) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    spine, version = _ready_draft(client, creator, people["sme"])
    base = _base(spine["id"], version["id"])
    assert client.post(f"{base}/publish", headers=creator).status_code == 409


def test_submit_needs_assigned_sme_and_passing_validation(
    client: TestClient, people: dict[str, Any]
) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, creator)
    version = _first_version(client, creator, spine["id"])
    base = _base(spine["id"], version["id"])
    client.post(f"{base}/rows", json={"fields": _row_payload("R-1")}, headers=creator)
    assert client.post(f"{base}/submit", headers=creator).status_code == 409  # no SME

    client.post(f"{base}/assign-sme", json={"sme_user_id": str(people["sme"])}, headers=creator)
    blank = _row_payload("R-2", Foundation_Standard_Ref="")
    client.post(f"{base}/rows", json={"fields": blank}, headers=creator)
    assert (
        client.post(f"{base}/submit", headers=creator).status_code == 409
    )  # empty column fails mechanical check


def test_assignee_must_be_an_sme_in_the_same_tenant(
    client: TestClient, people: dict[str, Any]
) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    spine = _create_spine(client, creator)
    version = _first_version(client, creator, spine["id"])
    base = _base(spine["id"], version["id"])
    viewer_id = str(people["viewer"])
    assert (
        client.post(
            f"{base}/assign-sme", json={"sme_user_id": viewer_id}, headers=creator
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"{base}/assign-sme",
            json={"sme_user_id": str(people["bravo_creator"])},
            headers=creator,
        ).status_code
        == 422
    )


def test_request_changes_requires_comment(client: TestClient, people: dict[str, Any]) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    sme = _token(client, "alpha", "sme@alpha.example.com")
    spine, version = _ready_draft(client, creator, people["sme"])
    base = _base(spine["id"], version["id"])
    client.post(f"{base}/submit", headers=creator)
    assert (
        client.post(f"{base}/request-changes", json={"comment": ""}, headers=sme).status_code == 422
    )


def test_publishing_supersedes_the_earlier_published_version(
    client: TestClient, people: dict[str, Any]
) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    sme = _token(client, "alpha", "sme@alpha.example.com")
    viewer = _token(client, "alpha", "viewer@alpha.example.com")
    spine, first = _ready_draft(client, creator, people["sme"])
    first_base = _base(spine["id"], first["id"])
    client.post(f"{first_base}/submit", headers=creator)
    client.post(f"{first_base}/approve", headers=sme)
    client.post(f"{first_base}/publish", headers=creator)

    second = client.post(
        f"{SPINES}/{spine['id']}/versions/{first['id']}/clone", headers=creator
    ).json()
    second_base = _base(spine["id"], second["id"])
    client.post(
        f"{second_base}/assign-sme", json={"sme_user_id": str(people["sme"])}, headers=creator
    )
    client.post(f"{second_base}/submit", headers=creator)
    client.post(f"{second_base}/approve", headers=sme)
    client.post(f"{second_base}/publish", headers=creator)

    viewer_versions = client.get(f"{SPINES}/{spine['id']}/versions", headers=viewer).json()
    assert [v["id"] for v in viewer_versions] == [second["id"]]
    admin_versions = client.get(f"{SPINES}/{spine['id']}/versions", headers=creator).json()
    statuses = {v["id"]: v["status"] for v in admin_versions}
    assert statuses[first["id"]] == "APPROVED"
    assert statuses[second["id"]] == "PUBLISHED"


def test_viewer_has_no_write_or_validation_access(
    client: TestClient, people: dict[str, Any]
) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    spine, version = _ready_draft(client, creator, people["sme"])
    base = _base(spine["id"], version["id"])
    viewer = _token(client, "alpha", "viewer@alpha.example.com")
    assert client.get(f"{base}/validation", headers=viewer).status_code == 404  # drafts hidden
    assert client.post(
        f"{base}/rows", json={"fields": _row_payload("X")}, headers=viewer
    ).status_code in (403, 404)


def test_audit_trail_records_actions_and_is_hidden_from_sme(
    client: TestClient, people: dict[str, Any]
) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    sme = _token(client, "alpha", "sme@alpha.example.com")
    spine, version = _ready_draft(client, creator, people["sme"])
    base = _base(spine["id"], version["id"])
    client.post(f"{base}/submit", headers=creator)
    client.post(f"{base}/request-changes", json={"comment": "More detail"}, headers=sme)

    trail = client.get(f"{base}/audit", headers=creator).json()
    actions = [event["action"] for event in trail]
    assert actions == ["assign_sme", "submit_for_review", "request_changes"]
    assert trail[-1]["detail"] == "More detail"
    assert client.get(f"{base}/audit", headers=sme).status_code == 403


def test_other_tenant_cannot_reach_review_actions(
    client: TestClient, people: dict[str, Any]
) -> None:
    creator = _token(client, "alpha", "creator@alpha.example.com")
    spine, version = _ready_draft(client, creator, people["sme"])
    base = _base(spine["id"], version["id"])
    client.post(f"{base}/submit", headers=creator)
    bravo = _token(client, "bravo", "creator@bravo.example.com")
    assert client.post(f"{base}/approve", headers=bravo).status_code == 404
    assert client.post(f"{base}/publish", headers=bravo).status_code == 404
