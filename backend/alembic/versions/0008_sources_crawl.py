"""Crawl results and evidence records, tenant-scoped with RLS.

Revision ID: 0008_sources_crawl
Revises: 0007_mcp
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0008_sources_crawl"
down_revision: str | None = "0007_mcp"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_PREDICATE = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
TENANT_TABLES = ("crawl_results", "evidence_records")


def upgrade() -> None:
    op.create_table(
        "crawl_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_crawl_results_tenant_id_tenants"),
            nullable=False,
        ),
        sa.Column(
            "library_source_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "library_sources.id",
                name="fk_crawl_results_library_source_id_library_sources",
            ),
            nullable=False,
        ),
        sa.Column(
            "requested_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", name="fk_crawl_results_requested_by_users"),
            nullable=False,
        ),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("method", sa.String(32), nullable=False),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("content_sha256", sa.String(64), nullable=True),
        sa.Column("error", sa.String(255), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("status IN ('READY', 'FAILED')", name="ck_crawl_results_status"),
    )
    op.create_index("ix_crawl_results_tenant_id", "crawl_results", ["tenant_id"])
    op.create_index("ix_crawl_results_library_source_id", "crawl_results", ["library_source_id"])

    op.create_table(
        "evidence_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_evidence_records_tenant_id_tenants"),
            nullable=False,
        ),
        sa.Column(
            "spine_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("spines.id", name="fk_evidence_records_spine_id_spines"),
            nullable=False,
        ),
        sa.Column(
            "library_source_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "library_sources.id",
                name="fk_evidence_records_library_source_id_library_sources",
            ),
            nullable=False,
        ),
        sa.Column(
            "crawl_result_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "crawl_results.id",
                name="fk_evidence_records_crawl_result_id_crawl_results",
            ),
            nullable=True,
        ),
        sa.Column("excerpt", sa.Text(), nullable=False),
        sa.Column("locator", sa.String(512), nullable=False, server_default=""),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", name="fk_evidence_records_created_by_users"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_evidence_records_tenant_id", "evidence_records", ["tenant_id"])
    op.create_index("ix_evidence_records_spine_id", "evidence_records", ["spine_id"])

    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            f"USING ({TENANT_PREDICATE}) WITH CHECK ({TENANT_PREDICATE})"
        )

    # Role name is a module constant substituted into a fixed template. No external input.
    grant_template = """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ROLE_NAME') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON crawl_results TO ROLE_NAME;
                GRANT SELECT, INSERT, UPDATE, DELETE ON evidence_records TO ROLE_NAME;
            END IF;
        END
        $$;
        """
    op.execute(grant_template.replace("ROLE_NAME", "spine_app"))


def downgrade() -> None:
    op.drop_table("evidence_records")
    op.drop_table("crawl_results")
