"""Enrichment worker read grants (Phase E)."""

from importlib.resources import files

from alembic import op

revision = "0020_enrichment"
down_revision = "0019_k12_generation"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("enrichment.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Enrichment grant rollback requires a reviewed rebuild plan")
