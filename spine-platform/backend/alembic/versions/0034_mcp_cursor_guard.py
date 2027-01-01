"""Approver cursor changes only through an approved commit_batch (Phase G)."""

from importlib.resources import files

from alembic import op

revision = "0034_mcp_cursor_guard"
down_revision = "0033_mcp_span_apply"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("mcp_cursor_guard.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Cursor guard rollback requires a reviewed plan")
