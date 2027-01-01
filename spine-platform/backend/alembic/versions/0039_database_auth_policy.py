"""Owner read policy on tenants for database identity functions (re-applies database_auth.sql)."""

from importlib.resources import files

from alembic import op

revision = "0039_database_auth_policy"
down_revision = "0038_database_auth"


def upgrade():
    # database_auth.sql is idempotent (IF NOT EXISTS, CREATE OR REPLACE, DROP POLICY IF EXISTS).
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("database_auth.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Database identity rollback requires a reviewed plan")
