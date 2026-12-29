"""Generation jobs table with RLS, tenant-scoped like 0004.

Revision ID: 0005_generation
Revises: 0004_sources_library
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0005_generation"
down_revision: str | None = "0004_sources_library"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_PREDICATE = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
TABLE = "generation_jobs"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_generation_jobs_tenant_id_tenants"),
            nullable=False,
        ),
        sa.Column(
            "spine_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("spines.id", name="fk_generation_jobs_spine_id_spines"),
            nullable=False,
        ),
        sa.Column(
            "library_source_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "library_sources.id", name="fk_generation_jobs_library_source_id_library_sources"
            ),
            nullable=False,
        ),
        sa.Column(
            "requested_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", name="fk_generation_jobs_requested_by_users"),
            nullable=False,
        ),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column(
            "result_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "spine_versions.id", name="fk_generation_jobs_result_version_id_spine_versions"
            ),
            nullable=True,
        ),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED')",
            name="ck_generation_jobs_status",
        ),
    )
    op.create_index("ix_generation_jobs_tenant_id", TABLE, ["tenant_id"])
    op.create_index("ix_generation_jobs_status", TABLE, ["status"])

    op.execute(f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {TABLE} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {TABLE} "
        f"USING ({TENANT_PREDICATE}) WITH CHECK ({TENANT_PREDICATE})"
    )

    # Role name is a fixed module constant. No external input reaches this statement.
    grant_template = """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ROLE_NAME') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON generation_jobs TO ROLE_NAME;
            END IF;
        END
        $$;
        """
    op.execute(grant_template.replace("ROLE_NAME", "spine_app"))


def downgrade() -> None:
    op.drop_table(TABLE)
