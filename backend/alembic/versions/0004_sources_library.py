"""Sources and library: tenant-shared library entries and Spine bindings, RLS.

Revision ID: 0004_sources_library
Revises: 0003_review_publish
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004_sources_library"
down_revision: str | None = "0003_review_publish"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_PREDICATE = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
TENANT_TABLES = ("library_sources", "spine_source_bindings")


def upgrade() -> None:
    source_type = postgresql.ENUM("TEXT", "URL", name="source_type", create_type=False)
    source_type.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "library_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_library_sources_tenant_id_tenants"),
            nullable=False,
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("source_type", source_type, nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", name="fk_library_sources_created_by_users"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_library_sources_tenant_id", "library_sources", ["tenant_id"])

    op.create_table(
        "spine_source_bindings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_spine_source_bindings_tenant_id_tenants"),
            nullable=False,
        ),
        sa.Column(
            "spine_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("spines.id", name="fk_spine_source_bindings_spine_id_spines"),
            nullable=False,
        ),
        sa.Column(
            "library_source_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "library_sources.id",
                name="fk_spine_source_bindings_library_source_id_library_sources",
            ),
            nullable=False,
        ),
        sa.Column(
            "bound_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", name="fk_spine_source_bindings_bound_by_users"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("spine_id", "library_source_id", name="uq_spine_source_binding"),
    )
    op.create_index("ix_spine_source_bindings_tenant_id", "spine_source_bindings", ["tenant_id"])
    op.create_index("ix_spine_source_bindings_spine_id", "spine_source_bindings", ["spine_id"])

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
                GRANT SELECT, INSERT, UPDATE, DELETE ON library_sources TO ROLE_NAME;
                GRANT SELECT, INSERT, UPDATE, DELETE ON spine_source_bindings TO ROLE_NAME;
            END IF;
        END
        $$;
        """
    op.execute(grant_template.replace("ROLE_NAME", "spine_app"))


def downgrade() -> None:
    op.drop_table("spine_source_bindings")
    op.drop_table("library_sources")
    postgresql.ENUM(name="source_type").drop(op.get_bind(), checkfirst=True)
