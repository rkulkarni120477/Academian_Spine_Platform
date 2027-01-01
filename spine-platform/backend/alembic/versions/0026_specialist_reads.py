"""Read grants for the review, evidence and USMO specialists (Phase F)."""

from importlib.resources import files

from alembic import op

revision = "0026_specialist_reads"
down_revision = "0025_alignment_apply"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("specialists.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Specialist read grant rollback requires a reviewed rebuild plan")
