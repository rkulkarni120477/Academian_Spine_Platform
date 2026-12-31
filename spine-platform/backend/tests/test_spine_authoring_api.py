"""Spine authoring API (route port slice 5): row writes, clone, validation and audit.

Real PostgreSQL on a disposable cluster with synthetic data, through the same fixtures as
test_spine_core_api.py. Expected state is read through the owner connection, because forced RLS
hides rows from the API role unless a tenant is set.
"""

import uuid

import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_spine_core_api import (  # noqa: F401 - api is a fixture
    CREATOR,
    DRAFT_SPINE,
    DRAFT_VERSION,
    OTHER_CREATOR,
    PUBLISHED_SPINE,
    PUBLISHED_VERSION,
    SME,
    TENANT_A,
    TENANT_B,
    VIEWER,
    api,
    headers,
)

from spine_platform.main import create_app

NEW_ROW = {
    "Course_ID_National": "NEW-101",
    "National_Skill_Statement": "New skill statement",
    "Suggested_Instr_Hours": "24",
}


def _base(spine, version):
    return f"/api/v1/spines/{spine}/versions/{version}"


def _owner_rows(database, version):
    with database.begin() as c:
        return (
            c.execute(
                sa.text(
                    "SELECT course_id_national, national_skill_statement, row_order "
                    "FROM spine_rows "
                    "WHERE spine_version_id = :v ORDER BY row_order"
                ),
                {"v": version},
            )
            .mappings()
            .all()
        )


def _owner_revision(database, version):
    with database.begin() as c:
        return c.execute(
            sa.text("SELECT content_revision FROM spine_versions WHERE id = :v"), {"v": version}
        ).scalar_one()


def _row_id(database, course_id):
    with database.begin() as c:
        return c.execute(
            sa.text("SELECT id FROM spine_rows WHERE course_id_national = :c"), {"c": course_id}
        ).scalar_one()


def test_creator_adds_a_row_and_the_revision_advances(api, database):  # noqa: F811
    client = TestClient(create_app())
    before = _owner_revision(database, DRAFT_VERSION)
    response = client.post(
        f"{_base(DRAFT_SPINE, DRAFT_VERSION)}/rows",
        json={"fields": NEW_ROW},
        headers=headers(CREATOR, TENANT_A),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["fields"]["Course_ID_National"] == "NEW-101"
    assert body["content_revision"] == before + 1
    assert _owner_revision(database, DRAFT_VERSION) == before + 1
    rows = _owner_rows(database, DRAFT_VERSION)
    assert rows[-1]["course_id_national"] == "NEW-101"


def test_stale_revision_is_a_conflict_and_changes_nothing(api, database):  # noqa: F811
    client = TestClient(create_app())
    row = _row_id(database, "v-course_id_national")
    before = _owner_revision(database, DRAFT_VERSION)
    response = client.patch(
        f"{_base(DRAFT_SPINE, DRAFT_VERSION)}/rows/{row}",
        json={"expected_revision": before + 99, "fields": {"National_Skill_Statement": "Changed"}},
        headers=headers(CREATOR, TENANT_A),
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"
    assert _owner_revision(database, DRAFT_VERSION) == before
    assert (
        _owner_rows(database, DRAFT_VERSION)[0]["national_skill_statement"]
        == "v-national_skill_statement"
    )


def test_update_with_current_revision_changes_the_row(api, database):  # noqa: F811
    client = TestClient(create_app())
    row = _row_id(database, "v-course_id_national")
    before = _owner_revision(database, DRAFT_VERSION)
    response = client.patch(
        f"{_base(DRAFT_SPINE, DRAFT_VERSION)}/rows/{row}",
        json={
            "expected_revision": before,
            "fields": {"National_Skill_Statement": "Changed statement"},
        },
        headers=headers(CREATOR, TENANT_A),
    )
    assert response.status_code == 200, response.text
    assert response.json()["fields"]["National_Skill_Statement"] == "Changed statement"
    assert (
        _owner_rows(database, DRAFT_VERSION)[0]["national_skill_statement"] == "Changed statement"
    )
    assert _owner_revision(database, DRAFT_VERSION) == before + 1


def test_duplicate_course_id_is_a_conflict(api, database):  # noqa: F811
    client = TestClient(create_app())
    response = client.post(
        f"{_base(DRAFT_SPINE, DRAFT_VERSION)}/rows",
        json={"fields": {"Course_ID_National": "v-course_id_national"}},
        headers=headers(CREATOR, TENANT_A),
    )
    assert response.status_code == 409
    assert len(_owner_rows(database, DRAFT_VERSION)) == 1


def test_invalid_values_are_rejected_before_any_write(api, database):  # noqa: F811
    client = TestClient(create_app())
    base = f"{_base(DRAFT_SPINE, DRAFT_VERSION)}/rows"
    headers_creator = headers(CREATOR, TENANT_A)
    bad_level = {"fields": {**NEW_ROW, "Course_Level": "Not a level"}}
    bad_hours = {"fields": {**NEW_ROW, "Suggested_Instr_Hours": "5000"}}
    unknown_column = {"fields": {"Not_A_Column": "x"}}
    for body in (bad_level, bad_hours, unknown_column):
        response = client.post(base, json=body, headers=headers_creator)
        assert response.status_code == 422, body
    assert len(_owner_rows(database, DRAFT_VERSION)) == 1


def test_viewer_and_sme_cannot_write_rows(api, database):  # noqa: F811
    client = TestClient(create_app())
    base = f"{_base(DRAFT_SPINE, DRAFT_VERSION)}/rows"
    for user in (VIEWER, SME):
        response = client.post(base, json={"fields": NEW_ROW}, headers=headers(user, TENANT_A))
        assert response.status_code == 403, user
    assert len(_owner_rows(database, DRAFT_VERSION)) == 1


def test_published_version_is_not_editable(api, database):  # noqa: F811
    client = TestClient(create_app())
    response = client.post(
        f"{_base(PUBLISHED_SPINE, PUBLISHED_VERSION)}/rows",
        json={"fields": NEW_ROW},
        headers=headers(CREATOR, TENANT_A),
    )
    assert response.status_code == 409
    assert _owner_rows(database, PUBLISHED_VERSION) == []


def test_other_tenant_cannot_write_a_draft(api, database):  # noqa: F811
    client = TestClient(create_app())
    response = client.post(
        f"{_base(DRAFT_SPINE, DRAFT_VERSION)}/rows",
        json={"fields": NEW_ROW},
        headers=headers(OTHER_CREATOR, TENANT_B),
    )
    assert response.status_code == 404
    assert len(_owner_rows(database, DRAFT_VERSION)) == 1


def test_clone_copies_rows_into_a_new_draft_and_leaves_the_source(api, database):  # noqa: F811
    client = TestClient(create_app())
    response = client.post(
        f"{_base(DRAFT_SPINE, DRAFT_VERSION)}/clone", headers=headers(CREATOR, TENANT_A)
    )
    assert response.status_code == 201, response.text
    cloned = response.json()
    assert cloned["version_number"] == 2
    assert cloned["status"] == "DRAFT"
    assert cloned["spine_id"] == str(DRAFT_SPINE)
    assert [r["course_id_national"] for r in _owner_rows(database, uuid.UUID(cloned["id"]))] == [
        "v-course_id_national"
    ]
    assert len(_owner_rows(database, DRAFT_VERSION)) == 1


def test_clone_is_refused_for_viewer_and_sme(api, database):  # noqa: F811
    client = TestClient(create_app())
    for user in (VIEWER, SME):
        response = client.post(
            f"{_base(DRAFT_SPINE, DRAFT_VERSION)}/clone", headers=headers(user, TENANT_A)
        )
        assert response.status_code == 403, user


def test_validation_reports_the_draft_and_is_read_only_for_viewers(api, database):  # noqa: F811
    client = TestClient(create_app())
    response = client.get(
        f"{_base(DRAFT_SPINE, DRAFT_VERSION)}/validation", headers=headers(CREATOR, TENANT_A)
    )
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["row_count"] == 1
    assert "passed" in report and "warnings" in report
    denied = client.get(
        f"{_base(DRAFT_SPINE, DRAFT_VERSION)}/validation", headers=headers(VIEWER, TENANT_A)
    )
    assert denied.status_code == 403


def test_audit_records_writes_and_is_refused_to_sme_and_viewer(api, database):  # noqa: F811
    client = TestClient(create_app())
    client.post(
        f"{_base(DRAFT_SPINE, DRAFT_VERSION)}/rows",
        json={"fields": NEW_ROW},
        headers=headers(CREATOR, TENANT_A),
    )
    response = client.get(
        f"{_base(DRAFT_SPINE, DRAFT_VERSION)}/audit", headers=headers(CREATOR, TENANT_A)
    )
    assert response.status_code == 200, response.text
    actions = [event["action"] for event in response.json()]
    assert "ROW_ADDED" in actions
    for user in (VIEWER, SME):
        denied = client.get(
            f"{_base(DRAFT_SPINE, DRAFT_VERSION)}/audit", headers=headers(user, TENANT_A)
        )
        assert denied.status_code == 403, user
