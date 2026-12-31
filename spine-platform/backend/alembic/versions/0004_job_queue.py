"""Durable PostgreSQL job queue with guarded worker claims (Phase E)."""

from importlib.resources import files

from alembic import op

revision = "0004_job_queue"
down_revision = "0003_identity"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("jobs.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Job queue rollback requires a reviewed drain plan for queued work")
