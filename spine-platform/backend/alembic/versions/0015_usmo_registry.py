"""USMO registry entries and concept proposals (Phase E, reference model)."""

from importlib.resources import files

from alembic import op

revision = "0015_usmo_registry"
down_revision = "0014_crawl_evidence"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("usmo.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("USMO registry rollback requires a reviewed rebuild plan")
