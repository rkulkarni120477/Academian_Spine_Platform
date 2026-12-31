"""Queue job kinds for K-12 generation and spine enrichment (Phase E)."""

from importlib.resources import files

from alembic import op

revision = "0018_k12_enrichment_job_kinds"
down_revision = "0017_taxonomy"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db")
        .joinpath("job_kinds_k12_enrichment.sql")
        .read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Job kind rollback requires a reviewed rebuild plan")
