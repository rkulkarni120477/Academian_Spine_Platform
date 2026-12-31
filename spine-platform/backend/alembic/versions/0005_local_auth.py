"""Local development password login: scrypt credentials and a narrow lookup (SPINE_ENV=local)."""

from importlib.resources import files

from alembic import op

revision = "0005_local_auth"
down_revision = "0004_job_queue"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("local_auth.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Local credentials rollback requires deleting local-only accounts first")
