"""K-12 generation worker grants: read the active K-12 subject taxonomy (Phase E)."""

from importlib.resources import files

from alembic import op

revision = "0019_k12_generation"
down_revision = "0018_k12_enrichment_job_kinds"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("k12_generation.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("K-12 generation grant rollback requires a reviewed rebuild plan")
