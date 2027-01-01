"""Approved span writes: replace_selected_rows and commit_batch (Phase G)."""

from importlib.resources import files

from alembic import op

revision = "0033_mcp_span_apply"
down_revision = "0032_mcp_delete_grants"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("mcp_span_apply.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Span write grant rollback requires a reviewed plan")
