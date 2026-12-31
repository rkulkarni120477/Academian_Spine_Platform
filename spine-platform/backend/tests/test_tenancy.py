import uuid

import pytest
import sqlalchemy as sa
from conftest import migrate
from sqlalchemy.exc import DBAPIError

from spine_platform.db.models import Base, Tenant, TenantMembership
from spine_platform.db.schema import DEFAULT_TENANT_ID, TENANT_TABLES
from spine_platform.db.session import TenantContext, TenantSession

A = uuid.UUID("10000000-0000-4000-8000-000000000001")
B = uuid.UUID("10000000-0000-4000-8000-000000000002")
USER_A = uuid.UUID("20000000-0000-4000-8000-000000000001")
USER_B = uuid.UUID("20000000-0000-4000-8000-000000000002")


def scope(connection, tenant, actor=None):
    connection.execute(
        sa.text(
            "SELECT set_config('app.tenant_id',:tenant,true),set_config('app.actor_id',:actor,true)"
        ),
        {"tenant": str(tenant), "actor": str(actor) if actor else ""},
    )


def fixture_row(table, **values):
    """Synthetic values only. Authority IDs are never generated for application use."""
    result = {}
    for column in table.columns:
        if (
            column.name in values
            or column.nullable
            or column.server_default is not None
            or column.computed is not None
        ):
            continue
        if column.name.endswith("sha256"):
            result[column.name] = "0" * 64
        elif isinstance(column.type, sa.UUID):
            result[column.name] = uuid.uuid4()
        elif isinstance(column.type, sa.Enum):
            result[column.name] = column.type.enums[0]
        elif isinstance(column.type, sa.Integer | sa.Numeric):
            result[column.name] = 1
        elif isinstance(column.type, sa.JSON):
            result[column.name] = {}
        elif isinstance(column.type, sa.Boolean):
            result[column.name] = True
        else:
            result[column.name] = "fixture"
    result.update(values)
    return result


def seed(engine):
    data = {}
    with engine.begin() as connection:
        connection.exec_driver_sql("SET LOCAL ROLE spine_schema_owner")
        for tenant, actor in [(A, USER_A), (B, USER_B)]:
            scope(connection, tenant, actor)
            connection.execute(
                sa.insert(Tenant),
                {"id": tenant, "slug": str(tenant), "name": "Synthetic test tenant"},
            )
            users = Base.metadata.tables["users"]
            connection.execute(
                users.insert(),
                {
                    "id": actor,
                    "email": f"{actor}@example.invalid",
                    "name": "Fixture user",
                    "role": "CREATOR",
                },
            )
            connection.execute(
                sa.insert(TenantMembership),
                {"tenant_id": tenant, "user_id": actor, "role": "CREATOR"},
            )
            spine = uuid.uuid4()
            version = uuid.uuid4()
            row = uuid.uuid4()
            for name, overrides in [
                ("spines", {"id": spine, "created_by": actor}),
                (
                    "spine_versions",
                    {"id": version, "spine_id": spine, "created_by": actor, "version_number": 1},
                ),
                ("spine_rows", {"id": row, "spine_version_id": version}),
                ("sources", {"spine_id": spine, "created_by": actor}),
                ("generation_jobs", {"spine_id": spine, "requested_by": actor}),
                (
                    "cre_exports",
                    {"spine_id": spine, "spine_version_id": version, "exported_by": actor},
                ),
            ]:
                table = Base.metadata.tables[name]
                connection.execute(
                    table.insert(), fixture_row(table, tenant_id=tenant, **overrides)
                )
            data[tenant] = {"spine": spine, "version": version, "row": row, "actor": actor}
    return data


def runtime(engine, username="test_api"):
    return sa.create_engine(
        engine.url.set(username=username), pool_size=1, max_overflow=0, hide_parameters=True
    )


@pytest.mark.parametrize(
    "table",
    [
        "spines",
        "spine_versions",
        "spine_rows",
        "sources",
        "generation_jobs",
        "cre_exports",
        "tenant_memberships",
        "users",
    ],
)
def test_inv1_unfiltered_queries_are_tenant_isolated(database, table):
    seed(database)
    api = runtime(database)
    try:
        for tenant in [A, B]:
            with TenantSession(api, scope=TenantContext(tenant)) as session:
                columns = "id" if table == "users" else "*"
                rows = session.execute(sa.text(f'SELECT {columns} FROM "{table}"')).mappings().all()
                assert len(rows) == 1
                assert (
                    rows[0]["id"] == (USER_A if tenant == A else USER_B)
                    if table == "users"
                    else rows[0]["tenant_id"] == tenant
                )
        with api.connect() as connection:
            assert connection.execute(sa.text(f'SELECT count(*) FROM "{table}"')).scalar_one() == 0
    finally:
        api.dispose()


def test_force_rls_all_tenant_tables_and_non_owner_roles(database):
    with database.connect() as connection:
        rows = connection.execute(
            sa.text(
                "SELECT relname,relrowsecurity,relforcerowsecurity FROM pg_class "
                "WHERE relnamespace='public'::regnamespace AND relkind='r'"
            )
        ).all()
        protected = TENANT_TABLES | {
            "tenants",
            "tenant_memberships",
            "action_proposals",
            "action_approvals",
        }
        states = {name: (enabled, forced) for name, enabled, forced in rows}
        assert all(states[name] == (True, True) for name in protected)
        connection.exec_driver_sql("SET LOCAL ROLE spine_schema_owner")
        assert connection.execute(sa.text("SELECT count(*) FROM tenants")).scalar_one() == 0
    api = runtime(database)
    try:
        with api.connect() as connection:
            assert (
                connection.execute(
                    sa.text(
                        "SELECT rolsuper OR rolbypassrls OR "
                        "pg_has_role(current_user,'spine_schema_owner','MEMBER') "
                        "FROM pg_roles WHERE rolname=current_user"
                    )
                ).scalar_one()
                is False
            )
    finally:
        api.dispose()


def test_cross_tenant_fk_insert_update_and_tenant_reassignment_fail(database):
    data = seed(database)
    api = runtime(database)
    try:
        with pytest.raises(DBAPIError), TenantSession(api, scope=TenantContext(A)) as session:
            table = Base.metadata.tables["spine_rows"]
            session.execute(
                table.insert(), fixture_row(table, tenant_id=A, spine_version_id=data[B]["version"])
            )
            session.commit()
        with pytest.raises(DBAPIError), TenantSession(api, scope=TenantContext(A)) as session:
            session.execute(
                sa.text("UPDATE spine_rows SET spine_version_id=:other WHERE id=:id"),
                {"other": data[B]["version"], "id": data[A]["row"]},
            )
            session.commit()
        with pytest.raises(DBAPIError), TenantSession(api, scope=TenantContext(A)) as session:
            session.execute(sa.text("UPDATE spines SET tenant_id=:other"), {"other": B})
            session.commit()
    finally:
        api.dispose()


def test_context_resets_on_commit_rollback_and_pool_reuse(database):
    seed(database)
    api = runtime(database)
    try:
        for tenant in [A, B, A]:
            with TenantSession(api, scope=TenantContext(tenant)) as session:
                assert session.execute(
                    sa.text("SELECT DISTINCT tenant_id FROM spines")
                ).scalars().all() == [tenant]
                session.commit()
                assert session.execute(sa.text("SELECT current_tenant_id()")).scalar_one() == tenant
                session.rollback()
            with api.connect() as connection:
                assert (
                    connection.execute(sa.text("SELECT current_tenant_id()")).scalar_one() is None
                )
                assert connection.execute(sa.text("SELECT count(*) FROM spines")).scalar_one() == 0
    finally:
        api.dispose()


def test_missing_context_insert_and_malformed_context_fail(database):
    data = seed(database)
    api = runtime(database)
    try:
        with pytest.raises(DBAPIError), api.begin() as connection:
            table = Base.metadata.tables["spine_rows"]
            connection.execute(
                table.insert(), fixture_row(table, tenant_id=A, spine_version_id=data[A]["version"])
            )
        with pytest.raises(DBAPIError), api.begin() as connection:
            connection.execute(sa.text("SELECT set_config('app.tenant_id','not-a-uuid',true)"))
            connection.execute(sa.text("SELECT * FROM spines"))
        with pytest.raises(TypeError):
            TenantSession(api)
        with pytest.raises(ValueError):
            TenantContext("unvalidated")
        with (
            pytest.raises(RuntimeError),
            TenantSession(database, scope=TenantContext(A)) as session,
        ):
            session.execute(sa.text("SELECT * FROM spines"))
    finally:
        api.dispose()


def test_legacy_backfill_preserves_content_and_role_meanings(empty_database):
    migrate(empty_database, "0001_reference")
    from spine_platform.db.schema import legacy_metadata

    legacy = legacy_metadata()
    roles = ["CREATOR", "SME_REVIEWER", "ADMIN", "VIEWER"]
    with empty_database.begin() as connection:
        connection.exec_driver_sql("SET LOCAL ROLE spine_schema_owner")
        ids = [uuid.uuid4() for _ in roles]
        for user, role in zip(ids, roles, strict=True):
            connection.execute(
                legacy.tables["users"].insert(),
                {
                    "id": user,
                    "email": f"{user}@example.invalid",
                    "name": "Legacy fixture",
                    "role": role,
                },
            )
        table = legacy.tables["spines"]
        spine_values = fixture_row(table, created_by=ids[0], name="Preserve this spine")
        connection.execute(table.insert(), spine_values)
        versions = legacy.tables["spine_versions"]
        version_values = fixture_row(
            versions,
            spine_id=spine_values["id"],
            created_by=ids[0],
            status="APPROVED",
            version_number=1,
        )
        connection.execute(versions.insert(), version_values)
        rows = legacy.tables["spine_rows"]
        connection.execute(rows.insert(), fixture_row(rows, spine_version_id=version_values["id"]))
        before_row = dict(connection.execute(rows.select()).mappings().one())
    migrate(empty_database)
    with empty_database.begin() as connection:
        connection.exec_driver_sql("SET LOCAL ROLE spine_schema_owner")
        scope(connection, DEFAULT_TENANT_ID)
        assert (
            connection.execute(sa.text("SELECT name FROM spines")).scalar_one()
            == "Preserve this spine"
        )
        assert set(
            connection.execute(sa.text("SELECT role FROM tenant_memberships")).scalars()
        ) == set(roles)
        after_row = dict(connection.execute(sa.text("SELECT * FROM spine_rows")).mappings().one())
        assert after_row.pop("tenant_id") == uuid.UUID(DEFAULT_TENANT_ID)
        assert after_row == before_row
        assert (
            connection.execute(sa.text("SELECT status::text FROM spine_versions")).scalar_one()
            == "APPROVED"
        )
        assert not any(
            c["name"] == "tenant_id" and c.get("default")
            for c in sa.inspect(connection).get_columns("spines")
        )


@pytest.mark.parametrize(
    "alteration", ["ADD COLUMN organization_id uuid", "ALTER COLUMN name TYPE text"]
)
def test_schema_drift_blocks_migration_before_backfill(empty_database, alteration):
    migrate(empty_database, "0001_reference")
    with empty_database.begin() as connection:
        connection.exec_driver_sql("ALTER TABLE sources " + alteration)
    with pytest.raises(RuntimeError, match="Schema drift"):
        migrate(empty_database)
    assert "tenants" not in sa.inspect(empty_database).get_table_names()
