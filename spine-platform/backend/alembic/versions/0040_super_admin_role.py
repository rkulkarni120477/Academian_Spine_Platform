"""SUPER_ADMIN role for platform super administrators, in every tenant (re-applies database_auth.sql)."""

from importlib.resources import files

from alembic import op

revision = "0040_super_admin_role"
down_revision = "0039_database_auth_policy"


def upgrade():
    # database_auth.sql is idempotent (CREATE OR REPLACE, IF NOT EXISTS, DROP POLICY IF EXISTS).
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("database_auth.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Database identity rollback requires a reviewed plan")
