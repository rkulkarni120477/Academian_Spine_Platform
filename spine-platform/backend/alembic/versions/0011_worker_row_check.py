"""Let the generation worker lock versions it writes rows under (Phase E)."""

from importlib.resources import files

from alembic import op

revision = "0011_worker_row_check"
down_revision = "0010_job_kinds"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("worker_row_check.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Worker row-check grant rollback requires a reviewed rebuild plan")
