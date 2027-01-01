"""MCP unpack cursor table (Phase G).

Tenant-scoped. The legacy spine_unpack_sessions table is kept as is.
"""

from importlib.resources import files

from alembic import op

revision = "0027_tenant_unpack_sessions"
down_revision = "0026_specialist_reads"


def upgrade():
    op.get_bind().exec_driver_sql(
        files("spine_platform.db")
        .joinpath("tenant_unpack_sessions.sql")
        .read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def downgrade():
    raise RuntimeError("Unpack cursor table rollback requires a reviewed rebuild plan")
