"""Catalogue versions, items and alignments (Phase E, reference model)."""

from importlib.resources import files

from alembic import op

revision = "0016_catalogues"
down_revision = "0015_usmo_registry"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("catalogues.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Catalogue rollback requires a reviewed rebuild plan")
