"""Human-approved enrichment apply: guarded reference-field updates (Phase E)."""

from importlib.resources import files

from alembic import op

revision = "0021_enrichment_apply"
down_revision = "0020_enrichment"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("enrichment_apply.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Enrichment apply rollback requires a reviewed rebuild plan")
