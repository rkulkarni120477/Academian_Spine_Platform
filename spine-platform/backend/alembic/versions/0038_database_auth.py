"""Database identity for token authentication, multi-role membership, and administration (additive)."""

from importlib.resources import files

from alembic import op

revision = "0038_database_auth"
down_revision = "0037_local_tenant_directory"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("database_auth.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Database identity rollback requires a reviewed plan")
