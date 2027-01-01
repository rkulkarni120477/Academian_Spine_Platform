"""Reference library list fields on tenant_library_sources (Phase H, additive)."""

from importlib.resources import files

from alembic import op

revision = "0036_library_list_columns"
down_revision = "0035_mcp_k12_grants"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("library_list_columns.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Library list column rollback requires a reviewed plan")
