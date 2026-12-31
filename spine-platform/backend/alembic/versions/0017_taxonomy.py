"""Controlled-vocabulary nodes such as the K-12 subject list (Phase E)."""

from importlib.resources import files

from alembic import op

revision = "0017_taxonomy"
down_revision = "0016_catalogues"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("taxonomy.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Taxonomy rollback requires a reviewed rebuild plan")
