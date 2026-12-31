import uuid
from datetime import UTC, datetime

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError
from test_tenancy import USER_A, USER_B, A, B, fixture_row, runtime, scope, seed

from spine_platform.db.models import ActionApproval, ActionProposal, Base
from spine_platform.db.session import TenantContext, TenantSession


def approve_version(engine, version, status="APPROVED"):
    """Move a draft through the legal lifecycle: API submits, human approves (and publishes)."""
    api = runtime(engine, "test_api")
    human = runtime(engine, "test_human")
    try:
        steps = [(api, "IN_REVIEW"), (human, "APPROVED")]
        if status == "PUBLISHED":
            steps.append((human, "PUBLISHED"))
        for role_engine, target in steps:
            with TenantSession(role_engine, scope=TenantContext(A, USER_A)) as session:
                session.execute(
                    sa.text(
                        "UPDATE spine_versions SET status=CAST(:status AS spine_status),"
                        "approved_at=CASE WHEN CAST(:status AS text)='APPROVED' THEN now() "
                        "ELSE approved_at END WHERE id=:id"
                    ),
                    {"id": version, "status": target},
                )
                session.commit()
    finally:
        api.dispose()
        human.dispose()


@pytest.mark.parametrize("status", ["APPROVED", "PUBLISHED"])
@pytest.mark.parametrize(
    "change",
    ["version_update", "version_delete", "row_insert", "row_update", "row_delete", "spine_cascade"],
)
def test_inv4_approved_version_content_is_immutable(database, change, status):
    data = seed(database)
    approve_version(database, data[A]["version"], status)
    api = runtime(database)
    try:
        with (
            pytest.raises(DBAPIError),
            TenantSession(api, scope=TenantContext(A, USER_A)) as session,
        ):
            if change == "version_update":
                session.execute(
                    sa.text("UPDATE spine_versions SET change_summary='modified' WHERE id=:id"),
                    {"id": data[A]["version"]},
                )
            elif change == "version_delete":
                session.execute(
                    sa.text("DELETE FROM spine_versions WHERE id=:id"), {"id": data[A]["version"]}
                )
            elif change == "row_insert":
                table = Base.metadata.tables["spine_rows"]
                session.execute(
                    table.insert(),
                    fixture_row(
                        table, tenant_id=A, spine_version_id=data[A]["version"], row_order=2
                    ),
                )
            elif change == "row_update":
                session.execute(
                    sa.text(
                        "UPDATE spine_rows SET national_skill_statement='modified' WHERE id=:id"
                    ),
                    {"id": data[A]["row"]},
                )
            elif change == "row_delete":
                session.execute(
                    sa.text("DELETE FROM spine_rows WHERE id=:id"), {"id": data[A]["row"]}
                )
            else:
                session.execute(
                    sa.text("DELETE FROM spines WHERE id=:id"), {"id": data[A]["spine"]}
                )
            session.commit()
        with TenantSession(api, scope=TenantContext(A)) as session:
            assert session.execute(sa.text("SELECT count(*) FROM spine_rows")).scalar_one() == 1
    finally:
        api.dispose()


def proposal(engine):
    worker = runtime(engine, "test_worker")
    try:
        with TenantSession(worker, scope=TenantContext(A)) as session:
            record = ActionProposal(
                tenant_id=A,
                agent_name="generation",
                action="UPDATE_ROWS",
                resource_type="spine",
                resource_id="fixture-resource",
                expected_revision=7,
                change={"text": "Exact proposed change"},
            )
            session.add(record)
            session.flush()
            result = {"id": record.id, "hash": record.proposal_hash, "change": record.change}
            session.commit()
            return result
    finally:
        worker.dispose()


@pytest.mark.parametrize("username", ["test_api", "test_worker"])
def test_inv3_runtime_roles_cannot_create_approval_or_spoof_human(database, username):
    seed(database)
    proposed = proposal(database)
    engine = runtime(database, username)
    try:
        with (
            pytest.raises(DBAPIError),
            TenantSession(engine, scope=TenantContext(A, USER_A)) as session,
        ):
            session.execute(
                sa.insert(ActionApproval),
                {
                    "id": uuid.uuid4(),
                    "tenant_id": A,
                    "proposal_id": proposed["id"],
                    "proposal_hash": proposed["hash"],
                    "approved_change": proposed["change"],
                    "actor_kind": "HUMAN",
                    "approved_by": USER_A,
                },
            )
            session.commit()
        with pytest.raises(DBAPIError), engine.begin() as connection:
            connection.exec_driver_sql("SET ROLE spine_human_approver")
        with (
            pytest.raises(DBAPIError),
            TenantSession(engine, scope=TenantContext(A, USER_A)) as session,
        ):
            session.execute(sa.text("UPDATE spine_versions SET status='APPROVED'"))
            session.commit()
    finally:
        engine.dispose()


@pytest.mark.parametrize("tamper", ["none", "payload", "hash", "actor", "actor_kind", "tenant"])
def test_human_approval_binds_exact_proposal_and_actor(database, tamper):
    seed(database)
    proposed = proposal(database)
    human = runtime(database, "test_human")
    values = {
        "id": uuid.uuid4(),
        "tenant_id": A,
        "proposal_id": proposed["id"],
        "proposal_hash": proposed["hash"],
        "approved_change": proposed["change"],
        "actor_kind": "HUMAN",
        "approved_by": USER_A,
    }
    if tamper == "payload":
        values["approved_change"] = {"text": "A different change"}
    elif tamper == "hash":
        values["proposal_hash"] = "0" * 64
    elif tamper == "actor":
        values["approved_by"] = USER_B
    elif tamper == "actor_kind":
        values["actor_kind"] = "AGENT"
    elif tamper == "tenant":
        values["tenant_id"] = B
    try:
        if tamper == "none":
            with TenantSession(human, scope=TenantContext(A, USER_A)) as session:
                session.execute(sa.insert(ActionApproval), values)
                session.commit()
                assert (
                    session.execute(sa.select(ActionApproval.approved_change)).scalar_one()
                    == proposed["change"]
                )
        else:
            with (
                pytest.raises(DBAPIError),
                TenantSession(human, scope=TenantContext(A, USER_A)) as session,
            ):
                session.execute(sa.insert(ActionApproval), values)
                session.commit()
    finally:
        human.dispose()


def test_append_only_proposals_approvals_and_audit_even_for_owner(database):
    seed(database)
    proposed = proposal(database)
    human = runtime(database, "test_human")
    try:
        with TenantSession(human, scope=TenantContext(A, USER_A)) as session:
            session.add(
                ActionApproval(
                    tenant_id=A,
                    proposal_id=proposed["id"],
                    proposal_hash=proposed["hash"],
                    approved_change=proposed["change"],
                    approved_by=USER_A,
                    actor_kind="HUMAN",
                )
            )
            session.commit()
    finally:
        human.dispose()
    with database.begin() as connection:
        connection.exec_driver_sql("SET LOCAL ROLE spine_schema_owner")
        scope(connection, A, USER_A)
        table = Base.metadata.tables["audit_events"]
        connection.execute(table.insert(), fixture_row(table, tenant_id=A))
    for table, field in [
        ("action_proposals", "resource_id"),
        ("audit_events", "action"),
        ("action_approvals", "proposal_hash"),
    ]:
        with pytest.raises(DBAPIError), database.begin() as connection:
            connection.exec_driver_sql("SET LOCAL ROLE spine_schema_owner")
            scope(connection, A)
            connection.execute(sa.text(f"UPDATE {table} SET {field}='tampered'"))
        with pytest.raises(DBAPIError), database.begin() as connection:
            connection.exec_driver_sql("SET LOCAL ROLE spine_schema_owner")
            scope(connection, A)
            connection.execute(sa.text(f"DELETE FROM {table}"))


def test_worker_cannot_commit_business_data_and_importer_cannot_read_it(database):
    data = seed(database)
    for username, query in [
        ("test_worker", "UPDATE spine_rows SET row_order=99"),
        ("test_importer", "SELECT * FROM spines"),
    ]:
        engine = runtime(database, username)
        try:
            with pytest.raises(DBAPIError), engine.begin() as connection:
                scope(connection, A)
                connection.execute(sa.text(query))
        finally:
            engine.dispose()
    api = runtime(database)
    try:
        with api.begin() as connection:
            assert (
                connection.execute(sa.text("SELECT count(*) FROM catalog_items")).scalar_one() == 0
            )
        with pytest.raises(DBAPIError), api.begin() as connection:
            connection.execute(sa.text("UPDATE catalog_items SET id=id"))
        with pytest.raises(DBAPIError), api.begin() as connection:
            connection.execute(sa.text("SELECT * FROM auth_sessions"))
        with pytest.raises(DBAPIError), api.begin() as connection:
            scope(connection, A)
            connection.execute(sa.text("SELECT password_hash FROM users"))
        with pytest.raises(DBAPIError), TenantSession(api, scope=TenantContext(A)) as session:
            table = Base.metadata.tables["spines"]
            session.execute(
                table.insert(), fixture_row(table, tenant_id=A, created_by=data[B]["actor"])
            )
            session.commit()
    finally:
        api.dispose()


def test_approved_cre_mapping_survives_creation_of_a_new_draft_version(database):
    data = seed(database)
    ids = {
        name: uuid.uuid4()
        for name in ["catalog", "version", "artifact", "job", "item", "concept", "alignment"]
    }
    entries = [
        ("catalogs", {"id": ids["catalog"], "code": "SYNTHETIC_FIXTURE", "created_by": USER_A}),
        (
            "catalog_versions",
            {"id": ids["version"], "catalog_id": ids["catalog"], "created_by": USER_A},
        ),
        (
            "catalog_source_artifacts",
            {"id": ids["artifact"], "catalog_id": ids["catalog"], "created_by": USER_A},
        ),
        (
            "catalog_import_jobs",
            {
                "id": ids["job"],
                "catalog_id": ids["catalog"],
                "catalog_version_id": ids["version"],
                "source_artifact_id": ids["artifact"],
                "requested_by": USER_A,
            },
        ),
        (
            "catalog_items",
            {
                "id": ids["item"],
                "catalog_id": ids["catalog"],
                "catalog_version_id": ids["version"],
                "import_job_id": ids["job"],
            },
        ),
        (
            "version_concepts",
            {
                "id": ids["concept"],
                "tenant_id": A,
                "spine_version_id": data[A]["version"],
                "origin": "MANUAL",
            },
        ),
        (
            "concept_alignments",
            {
                "id": ids["alignment"],
                "tenant_id": A,
                "version_concept_id": ids["concept"],
                "catalog_item_id": ids["item"],
                "origin": "MANUAL",
                "review_status": "APPROVED",
                "reviewed_by": USER_A,
                "reviewed_at": datetime.now(UTC),
            },
        ),
    ]
    with database.begin() as connection:
        connection.exec_driver_sql("SET LOCAL ROLE spine_schema_owner")
        scope(connection, A, USER_A)
        for name, values in entries:
            table = Base.metadata.tables[name]
            connection.execute(table.insert(), fixture_row(table, **values))
    approve_version(database, data[A]["version"])
    api = runtime(database)
    try:
        for query in [
            "DELETE FROM concept_alignments",
            "UPDATE concept_alignments SET review_status='REJECTED'",
            "UPDATE version_concepts SET proposed_text='changed'",
        ]:
            with pytest.raises(DBAPIError), TenantSession(api, scope=TenantContext(A)) as session:
                session.execute(sa.text(query))
                session.commit()
        with TenantSession(api, scope=TenantContext(A, USER_A)) as session:
            table = Base.metadata.tables["spine_versions"]
            session.execute(
                table.insert(),
                fixture_row(
                    table,
                    tenant_id=A,
                    spine_id=data[A]["spine"],
                    version_number=2,
                    created_by=USER_A,
                ),
            )
            session.commit()
            assert (
                session.execute(
                    sa.text("SELECT catalog_item_id FROM concept_alignments")
                ).scalar_one()
                == ids["item"]
            )
            assert session.execute(sa.text("SELECT count(*) FROM spine_versions")).scalar_one() == 2
    finally:
        api.dispose()


def test_content_write_locks_parent_against_concurrent_approval(database):
    data = seed(database)
    api = runtime(database)
    human = runtime(database, "test_human")
    try:
        with TenantSession(api, scope=TenantContext(A, USER_A)) as editing:
            editing.execute(sa.text("UPDATE spine_rows SET national_skill_statement='Draft edit'"))
            with (
                pytest.raises(DBAPIError),
                TenantSession(human, scope=TenantContext(A, USER_A)) as approving,
            ):
                approving.execute(sa.text("SET LOCAL lock_timeout='150ms'"))
                approving.execute(
                    sa.text("UPDATE spine_versions SET status='APPROVED' WHERE id=:id"),
                    {"id": data[A]["version"]},
                )
                approving.commit()
            editing.commit()
        approve_version(database, data[A]["version"])
        with pytest.raises(DBAPIError), TenantSession(api, scope=TenantContext(A)) as editing:
            editing.execute(sa.text("UPDATE spine_rows SET national_skill_statement='Late edit'"))
    finally:
        api.dispose()
        human.dispose()
