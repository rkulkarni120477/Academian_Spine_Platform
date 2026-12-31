import pytest
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError
from test_tenancy import A, B, fixture_row, runtime, scope, seed

from spine_platform.db.models import Base
from spine_platform.db.schema import LEGACY, TENANT_TABLES
from spine_platform.db.session import TenantContext, TenantSession


def test_every_legacy_tenant_relationship_has_a_composite_fk(database):
    inspector = sa.inspect(database)
    for table in TENANT_TABLES:
        actual = inspector.get_foreign_keys(table)
        for legacy in LEGACY["tables"][table]["foreign_keys"]:
            target = legacy["target"][0].split(".")[0]
            if target not in TENANT_TABLES | {"users"}:
                continue
            expected_table = "tenant_memberships" if target == "users" else target
            assert any(
                fk["constrained_columns"] == ["tenant_id", *legacy["columns"]]
                and fk["referred_table"] == expected_table
                for fk in actual
            )
        assert not next(c for c in inspector.get_columns(table) if c["name"] == "tenant_id")[
            "nullable"
        ]


def test_cross_tenant_updates_deletes_and_positive_draft_edit(database):
    data = seed(database)
    api = runtime(database)
    try:
        with TenantSession(api, scope=TenantContext(A)) as session:
            for sql in [
                "UPDATE spines SET name='wrong' WHERE id=:id",
                "DELETE FROM spines WHERE id=:id",
            ]:
                assert session.execute(sa.text(sql), {"id": data[B]["spine"]}).rowcount == 0
            assert (
                session.execute(
                    sa.text("UPDATE spine_rows SET national_skill_statement='Allowed draft edit'")
                ).rowcount
                == 1
            )
            session.commit()
        with TenantSession(api, scope=TenantContext(B)) as session:
            assert (
                session.execute(
                    sa.text("SELECT national_skill_statement FROM spine_rows")
                ).scalar_one()
                == "fixture"
            )
    finally:
        api.dispose()


@pytest.mark.parametrize(
    "sql",
    [
        "TRUNCATE spines CASCADE",
        "ALTER TABLE spines DISABLE ROW LEVEL SECURITY",
        "SET ROLE spine_schema_owner",
    ],
)
def test_runtime_cannot_bypass_security_with_ddl(database, sql):
    api = runtime(database)
    try:
        with pytest.raises(DBAPIError), api.begin() as connection:
            connection.exec_driver_sql(sql)
    finally:
        api.dispose()


def test_optional_fk_set_null_keeps_tenant_id(database):
    data = seed(database)
    api = runtime(database)
    try:
        with TenantSession(api, scope=TenantContext(A)) as session:
            session.execute(
                sa.text("UPDATE spines SET current_version_id=:version"),
                {"version": data[A]["version"]},
            )
            session.execute(
                sa.text("DELETE FROM spine_versions WHERE id=:version"),
                {"version": data[A]["version"]},
            )
            session.commit()
            row = session.execute(sa.text("SELECT tenant_id,current_version_id FROM spines")).one()
            assert row.tenant_id == A and row.current_version_id is None
    finally:
        api.dispose()


def test_natural_uniqueness_is_tenant_local(database):
    seed(database)
    table = Base.metadata.tables["custom_roles"]
    with database.begin() as connection:
        connection.exec_driver_sql("SET LOCAL ROLE spine_schema_owner")
        for tenant in [A, B]:
            scope(connection, tenant)
            connection.execute(
                table.insert(), fixture_row(table, tenant_id=tenant, name="Same role name")
            )
    with pytest.raises(DBAPIError), database.begin() as connection:
        connection.exec_driver_sql("SET LOCAL ROLE spine_schema_owner")
        scope(connection, A)
        connection.execute(table.insert(), fixture_row(table, tenant_id=A, name="same role name"))
