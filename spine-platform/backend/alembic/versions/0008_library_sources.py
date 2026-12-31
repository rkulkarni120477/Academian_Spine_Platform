"""Tenant source library and Spine bindings, reference model (Phase E)."""

from importlib.resources import files

from alembic import op

revision = "0008_library_sources"
down_revision = "0007_spine_transitions"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("library_sources.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Library source rollback requires a reviewed rebuild plan")
