"""Approver may renumber rows for an approved subject delete (Phase G)."""

from importlib.resources import files

from alembic import op

revision = "0032_mcp_delete_grants"
down_revision = "0031_mcp_delete_apply"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("mcp_delete_grants.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Renumber grant rollback requires a reviewed plan")
