"""Approver refusal messages in the row guard (Phase G). Keeps the enrichment wording."""

from importlib.resources import files

from alembic import op

revision = "0030_mcp_write_guard_messages"
down_revision = "0029_mcp_write_action"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db")
        .joinpath("mcp_write_guard_messages.sql")
        .read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Guard message rollback requires a reviewed plan")
