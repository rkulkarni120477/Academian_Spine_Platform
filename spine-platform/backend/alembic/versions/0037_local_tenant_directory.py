"""Local tenant directory for the landing page (SPINE_ENV=local only, additive)."""

from importlib.resources import files

from alembic import op

revision = "0037_local_tenant_directory"
down_revision = "0036_library_list_columns"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("local_tenant_directory.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    op.get_bind().exec_driver_sql("DROP FUNCTION IF EXISTS local_tenant_directory()")
