"""Approver may write K-12 JSON columns only through approved applies (Phase G)."""

from importlib.resources import files

from alembic import op

revision = "0035_mcp_k12_grants"
down_revision = "0034_mcp_cursor_guard"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("mcp_k12_grants.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("K-12 grant rollback requires a reviewed plan")
