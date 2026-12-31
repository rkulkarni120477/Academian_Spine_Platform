"""Opaque Cognito subjects and narrowly exposed refresh-family revocation."""

from importlib.resources import files

from alembic import op

revision = "0003_identity"
down_revision = "0002_tenancy"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db").joinpath("identity.sql").read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Identity rollback requires a reviewed migration and revocation plan")
