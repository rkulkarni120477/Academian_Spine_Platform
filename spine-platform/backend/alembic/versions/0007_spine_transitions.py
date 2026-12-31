"""Spine lifecycle transitions: database-enforced status rules and SME checks (Phase E)."""

from importlib.resources import files

from alembic import op

revision = "0007_spine_transitions"
down_revision = "0006_local_login_lookup"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("spine_transitions.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Spine transition rules rollback requires a reviewed rebuild plan")
