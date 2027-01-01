"""Tenant-aware LangGraph checkpoint tables (Phase F)."""

from importlib.resources import files

from alembic import op

revision = "0023_agent_checkpoints"
down_revision = "0022_enrichment_apply_guard"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("agent_checkpoints.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Checkpoint table rollback requires a reviewed rebuild plan")
