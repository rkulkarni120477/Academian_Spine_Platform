"""Enrichment runs, credential proposals, and generation retry state. All tenant-scoped under RLS.

Follows 0005_generation: ENABLE and FORCE RLS, one tenant predicate, grants to ``spine_app``
only when that role exists. Enrichment and credential rows are DRAFT or PROPOSED only.

Revision ID: 0009_enrichment
Revises: 0008_sources_crawl
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0009_enrichment"
down_revision: str | None = "0008_sources_crawl"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_PREDICATE = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
RUN_TABLE = "enrichment_runs"
PROPOSAL_TABLE = "credential_proposals"
GRANT_TEMPLATE = """
    DO $$
    BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ROLE_NAME') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE_NAME TO ROLE_NAME;
        END IF;
    END
    $$;
    """


def _enable_rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {table} "
        f"USING ({TENANT_PREDICATE}) WITH CHECK ({TENANT_PREDICATE})"
    )
    # Table and role names are fixed module constants. No external input reaches this statement.
    op.execute(GRANT_TEMPLATE.replace("TABLE_NAME", table).replace("ROLE_NAME", "spine_app"))


def upgrade() -> None:
    # Retry and step state on generation jobs (see app/services/generation/models.py).
    op.add_column(
        "generation_jobs",
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "generation_jobs",
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
    )
    op.add_column("generation_jobs", sa.Column("step", sa.String(32), nullable=True))
    op.add_column("generation_jobs", sa.Column("checkpoint_json", sa.Text(), nullable=True))

    op.create_table(
        RUN_TABLE,
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_enrichment_runs_tenant_id_tenants"),
            nullable=False,
        ),
        sa.Column(
            "spine_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("spines.id", name="fk_enrichment_runs_spine_id_spines"),
            nullable=False,
        ),
        sa.Column(
            "source_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "spine_versions.id", name="fk_enrichment_runs_source_version_id_spine_versions"
            ),
            nullable=False,
        ),
        sa.Column(
            "result_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "spine_versions.id", name="fk_enrichment_runs_result_version_id_spine_versions"
            ),
            nullable=True,
        ),
        sa.Column(
            "requested_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", name="fk_enrichment_runs_requested_by_users"),
            nullable=False,
        ),
        # Application-supplied bindings: [{"catalog_version_id", "field"}] (JSON text).
        sa.Column("bindings_json", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("step", sa.String(32), nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("checkpoint_json", sa.Text(), nullable=True),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED')",
            name="ck_enrichment_runs_status",
        ),
    )
    op.create_index("ix_enrichment_runs_tenant_id", RUN_TABLE, ["tenant_id"])
    op.create_index("ix_enrichment_runs_status", RUN_TABLE, ["status"])
    _enable_rls(RUN_TABLE)

    op.create_table(
        PROPOSAL_TABLE,
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_credential_proposals_tenant_id_tenants"),
            nullable=False,
        ),
        sa.Column(
            "spine_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("spines.id", name="fk_credential_proposals_spine_id_spines"),
            nullable=False,
        ),
        sa.Column("credential_name", sa.String(255), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        # The issuer: the user whose request produced this proposal. Barred from approving it.
        sa.Column(
            "proposed_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", name="fk_credential_proposals_proposed_by_users"),
            nullable=False,
        ),
        sa.Column("status", sa.String(20), nullable=False, server_default="PROPOSED"),
        sa.Column("items_json", sa.Text(), nullable=False),
        sa.Column("problems", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("status IN ('PROPOSED')", name="ck_credential_proposals_status"),
    )
    op.create_index("ix_credential_proposals_tenant_id", PROPOSAL_TABLE, ["tenant_id"])
    _enable_rls(PROPOSAL_TABLE)


def downgrade() -> None:
    op.drop_table(PROPOSAL_TABLE)
    op.drop_table(RUN_TABLE)
    op.drop_column("generation_jobs", "checkpoint_json")
    op.drop_column("generation_jobs", "step")
    op.drop_column("generation_jobs", "max_attempts")
    op.drop_column("generation_jobs", "attempt")
