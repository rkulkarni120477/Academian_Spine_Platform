"""Generation worker grants: new DRAFT versions and rows from library sources (Phase E)."""

from importlib.resources import files

from alembic import op

revision = "0009_generation_worker"
down_revision = "0008_library_sources"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("generation.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Generation worker grant rollback requires a reviewed rebuild plan")
