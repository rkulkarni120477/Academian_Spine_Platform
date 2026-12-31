"""Corrected enrichment apply guard: ordinary authoring edits pass through (Phase E)."""

from importlib.resources import files

from alembic import op

revision = "0022_enrichment_apply_guard"
down_revision = "0021_enrichment_apply"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db")
        .joinpath("enrichment_apply_guard.sql")
        .read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Enrichment apply guard rollback requires a reviewed rebuild plan")
