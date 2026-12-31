"""Local login lookup can read the owner's tenant memberships before a tenant is known (SPINE_ENV=local)."""

from importlib.resources import files

from alembic import op

revision = "0006_local_login_lookup"
down_revision = "0005_local_auth"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("local_login_lookup.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Local login lookup rollback requires deleting local-only accounts first")
