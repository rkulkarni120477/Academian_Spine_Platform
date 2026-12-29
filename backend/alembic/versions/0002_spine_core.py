"""Spine core: spines, versions, national 14-column rows, RLS.

Revision ID: 0002_spine_core
Revises: 0001_foundation
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_spine_core"
down_revision: str | None = "0001_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_PREDICATE = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
TENANT_TABLES = ("spines", "spine_versions", "spine_rows")
VERSION_STATUSES = (
    "DRAFT",
    "GENERATING",
    "GENERATED",
    "IN_REVIEW",
    "CHANGES_REQUESTED",
    "APPROVED",
    "PUBLISHED",
)
TEXT_COLUMNS = (
    "national_cluster",
    "national_pathway",
    "competency_domain",
    "national_skill_statement",
    "target_credential",
    "exam_objective_id",
    "workplace_skill_code_ces",
    "required_tool_category",
    "foundation_standard_ref",
)


def upgrade() -> None:
    status = postgresql.ENUM(*VERSION_STATUSES, name="version_status", create_type=False)
    status.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "spines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_spines_tenant_id_tenants"),
            nullable=False,
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", name="fk_spines_created_by_users"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_spines_tenant_id", "spines", ["tenant_id"])

    op.create_table(
        "spine_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_spine_versions_tenant_id_tenants"),
            nullable=False,
        ),
        sa.Column(
            "spine_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("spines.id", name="fk_spine_versions_spine_id_spines"),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("status", status, nullable=False),
        sa.Column(
            "parent_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "spine_versions.id", name="fk_spine_versions_parent_version_id_spine_versions"
            ),
            nullable=True,
        ),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", name="fk_spine_versions_created_by_users"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("spine_id", "version_number", name="uq_spine_versions_spine_number"),
    )
    op.create_index("ix_spine_versions_tenant_id", "spine_versions", ["tenant_id"])
    op.create_index("ix_spine_versions_spine_id", "spine_versions", ["spine_id"])

    text_cols = [
        sa.Column(name, sa.Text(), nullable=False, server_default="") for name in TEXT_COLUMNS
    ]
    op.create_table(
        "spine_rows",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_spine_rows_tenant_id_tenants"),
            nullable=False,
        ),
        sa.Column(
            "version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("spine_versions.id", name="fk_spine_rows_version_id_spine_versions"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("course_id_national", sa.String(120), nullable=False),
        sa.Column("course_level", sa.String(40), nullable=False, server_default=""),
        sa.Column("blooms_level", sa.String(40), nullable=False, server_default=""),
        sa.Column("suggested_instr_hours", sa.String(20), nullable=False, server_default=""),
        sa.Column("assessment_method", sa.String(80), nullable=False, server_default=""),
        *text_cols,
        sa.Column("content_revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint(
            "version_id", "course_id_national", name="uq_spine_rows_version_course"
        ),
    )
    op.create_index("ix_spine_rows_tenant_id", "spine_rows", ["tenant_id"])
    op.create_index("ix_spine_rows_version_id", "spine_rows", ["version_id"])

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
                GRANT SELECT, INSERT, UPDATE, DELETE ON spines TO ROLE_NAME;
                GRANT SELECT, INSERT, UPDATE, DELETE ON spine_versions TO ROLE_NAME;
                GRANT SELECT, INSERT, UPDATE, DELETE ON spine_rows TO ROLE_NAME;
            END IF;
        END
        $$;
        """
    op.execute(grant_template.replace("ROLE_NAME", "spine_app"))


def downgrade() -> None:
    op.drop_table("spine_rows")
    op.drop_table("spine_versions")
    op.drop_table("spines")
    postgresql.ENUM(name="version_status").drop(op.get_bind(), checkfirst=True)
