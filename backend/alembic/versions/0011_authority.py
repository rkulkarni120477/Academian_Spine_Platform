"""Authority layer: K-12 subject code on USMO entries, tenant-shared taxonomy nodes, RLS.

Revision ID: 0011_authority
Revises: 0009_enrichment
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0011_authority"
down_revision: str | None = "0009_enrichment"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_PREDICATE = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.add_column("usmo_entries", sa.Column("k12_subject_code", sa.String(120), nullable=True))
    op.create_table(
        "taxonomy_nodes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_taxonomy_nodes_tenant_id_tenants"),
            nullable=False,
        ),
        sa.Column("taxonomy_type", sa.String(60), nullable=False),
        sa.Column("code", sa.String(120), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("tenant_id", "taxonomy_type", "code", name="uq_taxonomy_nodes_code"),
    )
    op.create_index("ix_taxonomy_nodes_tenant_id", "taxonomy_nodes", ["tenant_id"])
    op.execute("ALTER TABLE taxonomy_nodes ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE taxonomy_nodes FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON taxonomy_nodes "
        f"USING ({TENANT_PREDICATE}) WITH CHECK ({TENANT_PREDICATE})"
    )
    # Role name is a fixed module constant. No external input.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'spine_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON taxonomy_nodes TO spine_app;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.drop_table("taxonomy_nodes")
    op.drop_column("usmo_entries", "k12_subject_code")
