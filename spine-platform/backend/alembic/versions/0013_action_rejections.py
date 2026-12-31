"""Human rejection record for agent proposals (Phase E approvals)."""

from importlib.resources import files

from alembic import op

revision = "0013_action_rejections"
down_revision = "0012_library_user_keys"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("action_rejections.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Rejection table rollback requires a reviewed rebuild plan")
