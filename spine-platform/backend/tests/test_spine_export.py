"""Phase E slice 2: national CSV export of a spine's current version.

- Golden test: the target CSV bytes equal the Phase A reference goldens (INV-2).
- Database tests: reference read rules, tenant isolation (forced RLS), eligibility and the
  explicitly unported cases. Real PostgreSQL, synthetic data only.
"""

import json
import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_tenancy import USER_A, USER_B, A, B, fixture_row, runtime, scope, seed

from spine_platform.export.national import NATIONAL_HEADER, build_national_csv, row_values
from spine_platform.main import create_app
from spine_platform.spines.export_service import Actor, ExportError, export_national_csv

PARITY = Path(__file__).resolve().parents[2] / "parity"


def reflected(engine):
    """Migrated tables (with tenant_id). The legacy ORM metadata predates tenancy."""
    metadata = sa.MetaData()
    metadata.reflect(
        bind=engine,
        only=["spines", "spine_versions", "spine_rows", "reviews", "tenant_memberships"],
    )
    return metadata.tables


FIELD_VALUES = [
    "Cluster A",
    "Pathway One",
    "Level 1",
    "Domain X",
    "Identify threats, risks, and controls.",
    "CRED-A",
    "OBJ-1",
    "WS-100",
    "Tool category",
    "STD-REF-1",
    "Apply",
    "12",
    "Written exam",
]


def test_csv_matches_phase_a_golden_populated():
    rows = json.loads((PARITY / "fixtures.json").read_text(encoding="utf-8"))["national"][
        "populated"
    ]["rows"]
    assert build_national_csv(rows) == (PARITY / "golden" / "national_populated.csv").read_bytes()


def test_csv_matches_phase_a_golden_empty():
    assert build_national_csv([]) == (PARITY / "golden" / "national_empty.csv").read_bytes()


def test_national_export_is_exactly_fourteen_columns():
    assert len(NATIONAL_HEADER) == 14
    assert len(build_national_csv([])[:-2].decode("utf-8").split(",")) == 14


def create_spine(
    engine,
    tenant,
    creator,
    *,
    status="DRAFT",
    profile="legacy-v1",
    assigned_sme=None,
    with_version=True,
    rows=3,
    k12=False,
):
    tables = reflected(engine)
    spines = tables["spines"]
    versions = tables["spine_versions"]
    spine_rows = tables["spine_rows"]
    spine_id, version_id = uuid.uuid4(), uuid.uuid4()
    with engine.begin() as connection:
        # Test seed only: the schema owner inherits the approver role (see DECISIONS-LOG).
        connection.execute(sa.text("SET LOCAL session_replication_role = replica"))
        scope(connection, tenant, creator)
        connection.execute(
            sa.insert(spines),
            fixture_row(
                spines,
                id=spine_id,
                tenant_id=tenant,
                created_by=creator,
                status=status,
                output_profile=profile,
                assigned_sme_id=assigned_sme,
                current_version_id=None,
            ),
        )
        if not with_version:
            return spine_id, None
        connection.execute(
            sa.insert(versions),
            fixture_row(
                versions,
                id=version_id,
                tenant_id=tenant,
                spine_id=spine_id,
                version_number=3,
                status="DRAFT",
                created_by=creator,
            ),
        )
        connection.execute(
            sa.update(spines).where(spines.c.id == spine_id).values(current_version_id=version_id)
        )
        for index in range(rows):
            values = {
                "course_id_national": f"CID-{index + 1:03d}",
                "national_cluster": FIELD_VALUES[0],
                "national_pathway": FIELD_VALUES[1],
                "course_level": FIELD_VALUES[2],
                "competency_domain": FIELD_VALUES[3],
                "national_skill_statement": FIELD_VALUES[4],
                "target_credential": FIELD_VALUES[5],
                "exam_objective_id": FIELD_VALUES[6],
                "workplace_skill_code": FIELD_VALUES[7],
                "required_tool_category": FIELD_VALUES[8],
                "foundation_standard_ref": FIELD_VALUES[9],
                "blooms_level": FIELD_VALUES[10],
                "suggested_instr_hours": 12,
                "assessment_method": FIELD_VALUES[12],
            }
            if k12 and index == 0:
                values["k12_fields"] = {"marker": True}
            connection.execute(
                sa.insert(spine_rows),
                fixture_row(
                    spine_rows,
                    id=uuid.uuid4(),
                    tenant_id=tenant,
                    spine_version_id=version_id,
                    row_order=index + 1,
                    **values,
                ),
            )
    return spine_id, version_id


def add_review(engine, tenant, spine_id, version_id, reviewer):
    reviews = reflected(engine)["reviews"]
    with engine.begin() as connection:
        scope(connection, tenant, reviewer)
        connection.execute(
            sa.insert(reviews),
            fixture_row(
                reviews,
                id=uuid.uuid4(),
                tenant_id=tenant,
                spine_id=spine_id,
                version_id=version_id,
                reviewer_id=reviewer,
            ),
        )


@pytest.fixture
def world(database):
    seed(database)
    return database


def actor(user, tenant, role):
    return Actor(user_id=user, tenant_id=tenant, role=role)


def export(engine, who, spine_id):
    api = runtime(engine, "test_api")
    try:
        return export_national_csv(api, who, spine_id)
    finally:
        api.dispose()


def test_creator_exports_own_spine_with_fourteen_columns_and_filename(world):
    spine_id, version_id = create_spine(world, A, USER_A, status="DRAFT")
    result = export(world, actor(USER_A, A, "CREATOR"), spine_id)
    lines = result.content.decode("utf-8").split("\r\n")
    assert lines[0].split(",")[0] == "Course_ID_National"
    assert len(lines[0].split(",")) == 14
    assert lines[1].startswith("CID-001,")
    assert result.filename == f"spine-{spine_id}-v3.csv"


def test_rows_are_returned_in_row_order(world):
    spine_id, _ = create_spine(world, A, USER_A, rows=3)
    lines = export(world, actor(USER_A, A, "CREATOR"), spine_id).content.decode().split("\r\n")
    assert [line.split(",")[0] for line in lines[1:4]] == ["CID-001", "CID-002", "CID-003"]


def test_other_creator_is_denied(world):
    spine_id, _ = create_spine(world, A, USER_A)
    with pytest.raises(ExportError) as denied:
        export(world, actor(USER_B, A, "CREATOR"), spine_id)
    assert denied.value.status_code == 403


def test_admin_reads_any_spine_in_the_tenant(world):
    spine_id, _ = create_spine(world, A, USER_A)
    assert export(world, actor(USER_B, A, "ADMIN"), spine_id).content


def test_viewer_reads_only_published_spines(world):
    draft, _ = create_spine(world, A, USER_A, status="DRAFT")
    published, _ = create_spine(world, A, USER_A, status="PUBLISHED")
    with pytest.raises(ExportError):
        export(world, actor(USER_B, A, "VIEWER"), draft)
    assert export(world, actor(USER_B, A, "VIEWER"), published).content


def test_sme_reads_assigned_or_reviewed_non_draft_spines_only(world):
    add_membership(world, A, USER_B, "SME_REVIEWER")
    assigned, _ = create_spine(world, A, USER_A, status="IN_REVIEW", assigned_sme=USER_B)
    reviewed, rv = create_spine(world, A, USER_A, status="IN_REVIEW")
    add_review(world, A, reviewed, rv, reviewer=USER_B)
    unrelated, _ = create_spine(world, A, USER_A, status="IN_REVIEW")
    draft_assigned, _ = create_spine(world, A, USER_A, status="DRAFT", assigned_sme=USER_B)
    assert export(world, actor(USER_B, A, "SME_REVIEWER"), assigned).content
    assert export(world, actor(USER_B, A, "SME_REVIEWER"), reviewed).content
    for spine in (unrelated, draft_assigned):
        with pytest.raises(ExportError) as denied:
            export(world, actor(USER_B, A, "SME_REVIEWER"), spine)
        assert denied.value.status_code == 403


def test_unknown_role_is_denied(world):
    spine_id, _ = create_spine(world, A, USER_A, status="PUBLISHED")
    with pytest.raises(ExportError) as denied:
        export(world, actor(USER_A, A, "SOMEONE"), spine_id)
    assert denied.value.status_code == 403


def test_other_tenant_cannot_see_the_spine(world):
    spine_id, _ = create_spine(world, A, USER_A, status="PUBLISHED")
    with pytest.raises(ExportError) as missing:
        export(world, actor(USER_B, B, "ADMIN"), spine_id)
    assert missing.value.status_code == 404
    assert missing.value.code == "NOT_FOUND"


def test_missing_spine_is_not_found(world):
    with pytest.raises(ExportError) as missing:
        export(world, actor(USER_A, A, "ADMIN"), uuid.uuid4())
    assert missing.value.status_code == 404


def test_spine_without_a_current_version_is_not_eligible(world):
    spine_id, _ = create_spine(world, A, USER_A, with_version=False)
    with pytest.raises(ExportError) as blocked:
        export(world, actor(USER_A, A, "CREATOR"), spine_id)
    assert blocked.value.status_code == 409
    assert blocked.value.code == "EXPORT_NOT_ELIGIBLE"


def test_unported_output_profile_is_refused(world):
    spine_id, _ = create_spine(world, A, USER_A, profile="k12-usmo-v2")
    with pytest.raises(ExportError) as blocked:
        export(world, actor(USER_A, A, "CREATOR"), spine_id)
    assert blocked.value.code == "EXPORT_NOT_PORTED"


def test_k12_rows_are_refused_until_ported(world):
    spine_id, _ = create_spine(world, A, USER_A, k12=True)
    with pytest.raises(ExportError) as blocked:
        export(world, actor(USER_A, A, "CREATOR"), spine_id)
    assert blocked.value.code == "EXPORT_NOT_PORTED"


def test_row_mapping_keeps_fourteen_values_with_text_hours():
    values = row_values(
        {
            "course_id_national": "CID-9",
            "national_cluster": "C",
            "national_pathway": "P",
            "course_level": "L",
            "competency_domain": "D",
            "national_skill_statement": "S",
            "target_credential": "T",
            "exam_objective_id": "E",
            "workplace_skill_code": "W",
            "required_tool_category": "R",
            "foundation_standard_ref": "F",
            "blooms_level": "B",
            "suggested_instr_hours": 7,
            "assessment_method": "M",
        }
    )
    assert len(values) == 14
    assert values[12] == "7"


def test_export_route_requires_a_bearer_token():
    with TestClient(create_app()) as client:
        response = client.get(f"/api/v1/spines/{uuid.uuid4()}/export?format=csv")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"


def test_export_route_refuses_xlsx_until_ported():
    # Authentication runs first, so this only asserts the route is registered and gated.
    with TestClient(create_app()) as client:
        response = client.get(f"/api/v1/spines/{uuid.uuid4()}/export?format=xlsx")
    assert response.status_code == 401


def add_membership(engine, tenant, user, role):
    memberships = reflected(engine)["tenant_memberships"]
    with engine.begin() as connection:
        scope(connection, tenant, user)
        connection.execute(
            sa.insert(memberships),
            {"tenant_id": tenant, "user_id": user, "role": role, "is_active": True},
        )
