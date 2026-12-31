"""Composite tenant membership keys on the library tables (Phase E)."""

from importlib.resources import files

from alembic import op

revision = "0012_library_user_keys"
down_revision = "0011_worker_row_check"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("library_user_keys.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Library user key rollback requires a reviewed rebuild plan")
