"""Review queue and user directory (Phase E): role rules, assignment and tenant isolation."""

import uuid

import sqlalchemy as sa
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

from spine_platform.export.national import NATIONAL_HEADER
from spine_platform.main import create_app

OTHER_SME = uuid.UUID("60000000-0000-4000-8000-000000000005")
ADMIN = uuid.UUID("60000000-0000-4000-8000-000000000006")
INACTIVE = uuid.UUID("60000000-0000-4000-8000-000000000007")


def _add_user(database, user, email, role, tenant, *, active=True):
    with database.begin() as c:
        c.execute(
            sa.text(
                "INSERT INTO users (id, email, name, role, cognito_sub, is_active) "
                "VALUES (:id, :email, :name, CAST(:role AS user_role), :sub, :active)"
            ),
            {
                "id": user,
                "email": email,
                "name": email,
                "role": role,
                "sub": str(user),
                "active": active,
            },
        )
        c.execute(
            sa.text(
                "INSERT INTO tenant_memberships (tenant_id, user_id, role, is_active) "
                "VALUES (:t, :u, CAST(:r AS user_role), :active)"
            ),
            {"t": tenant, "u": user, "r": role, "active": active},
        )


def _make_row_valid(database, client):
    """Fill all 14 national fields with valid values, so the mechanical check passes."""
    with database.begin() as c:
        revision = c.execute(
            sa.text("SELECT content_revision FROM spine_versions WHERE id = :v"),
            {"v": DRAFT_VERSION},
        ).scalar_one()
        row = c.execute(
            sa.text("SELECT id FROM spine_rows WHERE spine_version_id = :v"), {"v": DRAFT_VERSION}
        ).scalar_one()
    fields = {header: f"valid {header}" for header in NATIONAL_HEADER}
    fields.update(
        {
            "Course_ID_National": "REV-1",
            "Course_Level": "Introductory",
            "Blooms_Level": "Apply",
            "Assessment_Method": "Quiz",
            "Suggested_Instr_Hours": "12",
        }
    )
    response = client.patch(
        f"/api/v1/spines/{DRAFT_SPINE}/versions/{DRAFT_VERSION}/rows/{row}",
        json={"expected_revision": revision, "fields": fields},
        headers=headers(CREATOR, TENANT_A),
    )
    assert response.status_code == 200, response.text


def _submit_for_sme(client, sme, database=None):
    if database is not None:
        _make_row_valid(database, client)
    assign = client.post(
        f"/api/v1/spines/{DRAFT_SPINE}/versions/{DRAFT_VERSION}/assign-sme",
        json={"sme_user_id": str(sme)},
        headers=headers(CREATOR, TENANT_A),
    )
    assert assign.status_code in (200, 201), assign.text
    submit = client.post(
        f"/api/v1/spines/{DRAFT_SPINE}/versions/{DRAFT_VERSION}/submit",
        headers=headers(CREATOR, TENANT_A),
    )
    assert submit.status_code in (200, 201), submit.text


def _queue(client, user, tenant=TENANT_A):
    return client.get("/api/v1/reviews/queue", headers=headers(user, tenant))


def test_assigned_sme_sees_the_submitted_version_with_its_submission_time(api, database):  # noqa: F811
    client = TestClient(create_app())
    _submit_for_sme(client, SME, database)
    response = _queue(client, SME)
    assert response.status_code == 200, response.text
    items = response.json()
    assert [i["version_id"] for i in items] == [str(DRAFT_VERSION)]
    assert items[0]["status"] == "IN_REVIEW"
    assert items[0]["submitted_at"] is not None


def test_sme_not_assigned_sees_nothing(api, database):  # noqa: F811
    _add_user(database, OTHER_SME, "other-sme@local.invalid", "SME_REVIEWER", TENANT_A)
    client = TestClient(create_app())
    _submit_for_sme(client, SME, database)
    assert _queue(client, OTHER_SME).json() == []


def test_creator_and_viewer_cannot_open_the_queue(api):  # noqa: F811
    client = TestClient(create_app())
    assert _queue(client, CREATOR).status_code == 403
    assert _queue(client, VIEWER).status_code == 403


def test_directory_lists_active_tenant_users_for_creators(api):  # noqa: F811
    client = TestClient(create_app())
    response = client.get("/api/v1/directory/users", headers=headers(CREATOR, TENANT_A))
    assert response.status_code == 200, response.text
    emails = {u["email"] for u in response.json()}
    assert {"creator@local.invalid", "sme@local.invalid", "viewer@local.invalid"} <= emails
    assert "other@local.invalid" not in emails  # tenant B
    for user in response.json():
        assert set(user) == {"id", "name", "email", "role", "is_active"}


def test_directory_role_filter_and_inactive_rules(api, database):  # noqa: F811
    _add_user(database, INACTIVE, "left@local.invalid", "SME_REVIEWER", TENANT_A, active=False)
    client = TestClient(create_app())
    smes = client.get(
        "/api/v1/directory/users?role=SME_REVIEWER", headers=headers(CREATOR, TENANT_A)
    ).json()
    assert [u["email"] for u in smes] == ["sme@local.invalid"]

    creator_inactive = client.get(
        "/api/v1/directory/users?include_inactive=true", headers=headers(CREATOR, TENANT_A)
    )
    assert creator_inactive.status_code == 403

    _add_user(database, ADMIN, "admin@local.invalid", "ADMIN", TENANT_A)
    admin_all = client.get(
        "/api/v1/directory/users?include_inactive=true", headers=headers(ADMIN, TENANT_A)
    ).json()
    assert "left@local.invalid" in {u["email"] for u in admin_all}


def test_sme_and_viewer_cannot_read_the_directory(api):  # noqa: F811
    client = TestClient(create_app())
    assert client.get("/api/v1/directory/users", headers=headers(SME, TENANT_A)).status_code == 403
    assert (
        client.get("/api/v1/directory/users", headers=headers(VIEWER, TENANT_A)).status_code == 403
    )


def test_other_tenant_creator_sees_only_their_own_directory(api):  # noqa: F811
    client = TestClient(create_app())
    response = client.get("/api/v1/directory/users", headers=headers(OTHER_CREATOR, TENANT_B))
    emails = {u["email"] for u in response.json()}
    assert "creator@local.invalid" not in emails
    assert "other@local.invalid" in emails


def test_admin_sees_every_version_in_the_queue(api, database):  # noqa: F811
    _add_user(database, ADMIN, "admin@local.invalid", "ADMIN", TENANT_A)
    client = TestClient(create_app())
    _submit_for_sme(client, SME, database)
    items = _queue(client, ADMIN).json()
    assert [i["version_id"] for i in items] == [str(DRAFT_VERSION)]


def _seed_sme_review(database, review_id, reviewer, status="PENDING"):
    # The target does not create review rows yet (review creation is not ported).
    # This seeds one directly, so the reference-shaped read can be tested.
    with database.begin() as c:
        c.execute(
            sa.text(
                "INSERT INTO reviews (id, tenant_id, spine_id, version_id, reviewer_id, status, "
                "review_type) VALUES (:id, :tenant, :spine, :version, :reviewer, "
                "CAST(:status AS review_status), 'SME')"
            ),
            {
                "id": review_id,
                "tenant": TENANT_A,
                "spine": DRAFT_SPINE,
                "version": DRAFT_VERSION,
                "reviewer": reviewer,
                "status": status,
            },
        )


def test_assigned_reviews_envelope_lists_only_active_sme_reviews(api, database):  # noqa: F811
    client = TestClient(create_app())
    active = uuid.UUID("70000000-0000-4000-8000-000000000001")
    done = uuid.UUID("70000000-0000-4000-8000-000000000002")
    _seed_sme_review(database, active, SME, "IN_PROGRESS")
    _seed_sme_review(database, done, SME, "COMPLETED")
    response = client.get("/api/v1/reviews/assigned", headers=headers(SME, TENANT_A))
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"items"}
    assert [item["id"] for item in body["items"]] == [str(active)]
    item = body["items"][0]
    assert item["spine_id"] == str(DRAFT_SPINE)
    assert item["version_id"] == str(DRAFT_VERSION)
    assert item["review_type"] == "SME"
    assert item["status"] == "IN_PROGRESS"
    for key in ("version_status", "content_revision", "review_due_date", "reviewer_name"):
        assert key in item


def test_assigned_reviews_are_private_to_the_reviewer_and_role(api, database):  # noqa: F811
    client = TestClient(create_app())
    review = uuid.UUID("70000000-0000-4000-8000-000000000003")
    _add_user(database, OTHER_SME, "other-sme@local.invalid", "SME_REVIEWER", TENANT_A)
    _seed_sme_review(database, review, SME)
    other = client.get("/api/v1/reviews/assigned", headers=headers(OTHER_SME, TENANT_A))
    assert other.status_code == 200
    assert other.json() == {"items": []}
    creator = client.get("/api/v1/reviews/assigned", headers=headers(CREATOR, TENANT_A))
    assert creator.status_code == 403


def test_submit_creates_one_pending_sme_review_for_the_assigned_reviewer(api, database):  # noqa: F811
    client = TestClient(create_app())
    _submit_for_sme(client, SME, database)
    listed = client.get("/api/v1/reviews/assigned", headers=headers(SME, TENANT_A))
    assert listed.status_code == 200, listed.text
    items = listed.json()["items"]
    assert len(items) == 1
    assert items[0]["status"] == "PENDING"
    assert items[0]["review_type"] == "SME"
    assert items[0]["version_id"] == str(DRAFT_VERSION)
    assert items[0]["version_status"] == "IN_REVIEW"
    with database.begin() as c:
        count = c.execute(
            sa.text("SELECT count(*) FROM reviews WHERE version_id = :v"), {"v": DRAFT_VERSION}
        ).scalar_one()
    assert count == 1
