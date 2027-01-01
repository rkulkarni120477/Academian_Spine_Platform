"""Human-approved ALIGN_CATALOGUE apply: guarded alignment insert (Phase F)."""

from importlib.resources import files

from alembic import op

revision = "0025_alignment_apply"
down_revision = "0024_checkpoint_writes_no_fk"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("alignment_apply.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Alignment apply rollback requires a reviewed rebuild plan")
