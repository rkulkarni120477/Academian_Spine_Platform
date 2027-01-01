"""Approved MCP row writes: approver grants and the extended row guard (Phase G)."""

from importlib.resources import files

from alembic import op

revision = "0028_mcp_write_apply"
down_revision = "0027_tenant_unpack_sessions"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("mcp_write_apply.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Approved MCP write guard rollback requires a reviewed plan")
