"""Approved MCP subject deletes: delete guard and renumbering rule (Phase G)."""

from importlib.resources import files

from alembic import op

revision = "0031_mcp_delete_apply"
down_revision = "0030_mcp_write_guard_messages"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("mcp_delete_apply.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Approved MCP delete guard rollback requires a reviewed plan")
