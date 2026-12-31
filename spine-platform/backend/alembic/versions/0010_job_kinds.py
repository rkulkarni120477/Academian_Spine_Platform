"""Add the GENERATE_SPINE job kind to the durable queue (Phase E)."""

from importlib.resources import files

from alembic import op

revision = "0010_job_kinds"
down_revision = "0009_generation_worker"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("job_kinds.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Job kind rollback requires a reviewed rebuild plan")
