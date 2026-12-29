"""USMO registry, catalogs, concepts and alignments (tenant-shared), RLS.

Revision ID: 0006_usmo_catalog
Revises: 0005_generation
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0006_usmo_catalog"
down_revision: str | None = "0005_generation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_PREDICATE = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
TENANT_TABLES = ("usmo_entries", "catalog_versions", "catalog_items", "concepts", "alignments")


def _uuid(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, postgresql.UUID(as_uuid=True), nullable=nullable)


def _tenant(table: str) -> sa.Column:
    return sa.Column(
        "tenant_id",
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("tenants.id", name=f"fk_{table}_tenant_id_tenants"),
        nullable=False,
    )


def _created(table: str = "") -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )


def upgrade() -> None:
    op.create_table(
        "usmo_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _tenant("usmo_entries"),
        sa.Column("usmo_id", sa.String(255), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", name="fk_usmo_entries_created_by_users"),
            nullable=False,
        ),
        _created(),
        sa.UniqueConstraint("tenant_id", "usmo_id", name="uq_usmo_entries_tenant_usmo"),
    )

    op.create_table(
        "catalog_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _tenant("catalog_versions"),
        sa.Column("catalog_key", sa.String(120), nullable=False),
        sa.Column("version_label", sa.String(120), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="DRAFT"),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", name="fk_catalog_versions_created_by_users"),
            nullable=False,
        ),
        _created(),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'RETIRED')", name="ck_catalog_versions_status"
        ),
        sa.UniqueConstraint(
            "tenant_id", "catalog_key", "version_label", name="uq_catalog_versions"
        ),
    )

    op.create_table(
        "catalog_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _tenant("catalog_items"),
        sa.Column(
            "catalog_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("catalog_versions.id", name="fk_catalog_items_version_id"),
            nullable=False,
        ),
        sa.Column("external_id", sa.String(255), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("uri", sa.Text(), nullable=True),
        sa.UniqueConstraint(
            "catalog_version_id", "external_id", name="uq_catalog_items_version_ext"
        ),
    )
    op.create_index(
        "ix_catalog_items_tenant_external", "catalog_items", ["tenant_id", "external_id"]
    )

    op.create_table(
        "concepts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _tenant("concepts"),
        sa.Column(
            "spine_row_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("spine_rows.id", name="fk_concepts_spine_row_id"),
            nullable=True,
        ),
        sa.Column(
            "usmo_entry_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("usmo_entries.id", name="fk_concepts_usmo_entry_id"),
            nullable=True,
        ),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("origin", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="PROPOSED"),
        _created(),
        sa.CheckConstraint("origin IN ('MANUAL', 'LEGACY_BACKFILL')", name="ck_concepts_origin"),
        sa.CheckConstraint(
            "status IN ('PROPOSED', 'APPROVED', 'REJECTED')", name="ck_concepts_status"
        ),
        sa.UniqueConstraint("spine_row_id", "origin", name="uq_concepts_row_origin"),
    )

    op.create_table(
        "alignments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _tenant("alignments"),
        sa.Column(
            "concept_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("concepts.id", name="fk_alignments_concept_id"),
            nullable=False,
        ),
        sa.Column(
            "catalog_item_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("catalog_items.id", name="fk_alignments_catalog_item_id"),
            nullable=False,
        ),
        sa.Column("alignment_type", sa.String(40), nullable=False),
        sa.Column("origin", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="PROPOSED"),
        sa.Column("rationale", sa.Text(), nullable=False, server_default=""),
        _created(),
        sa.CheckConstraint("origin IN ('MANUAL', 'LEGACY_BACKFILL')", name="ck_alignments_origin"),
        sa.CheckConstraint(
            "status IN ('PROPOSED', 'APPROVED', 'REJECTED')", name="ck_alignments_status"
        ),
        sa.UniqueConstraint(
            "concept_id", "catalog_item_id", "alignment_type", name="uq_alignments_triple"
        ),
    )

    for table in TENANT_TABLES:
        op.create_index(f"ix_{table}_tenant_id", table, ["tenant_id"])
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
                GRANT SELECT, INSERT, UPDATE, DELETE ON usmo_entries, catalog_versions,
                    catalog_items, concepts, alignments TO ROLE_NAME;
            END IF;
        END
        $$;
        """
    op.execute(grant_template.replace("ROLE_NAME", "spine_app"))


def downgrade() -> None:
    op.drop_table("alignments")
    op.drop_table("concepts")
    op.drop_table("catalog_items")
    op.drop_table("catalog_versions")
    op.drop_table("usmo_entries")
