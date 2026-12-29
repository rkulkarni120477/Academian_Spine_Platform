"""MCP client credentials, agent-write proposals, and audit rows for client calls.

Revision ID: 0007_mcp
Revises: 0006_usmo_catalog
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0007_mcp"
down_revision: str | None = "0006_usmo_catalog"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_PREDICATE = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
RUNTIME_ROLE = "spine_app"


GRANT_TEMPLATE = """
    DO $$
    BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ROLE_NAME') THEN
            GRANT PRIVILEGES ON TABLE_NAME TO ROLE_NAME;
        END IF;
    END
    $$;
    """


def _grant(table: str, privileges: str) -> None:
    op.execute(
        GRANT_TEMPLATE.replace("PRIVILEGES", privileges)
        .replace("TABLE_NAME", table)
        .replace("ROLE_NAME", RUNTIME_ROLE)
    )


def upgrade() -> None:
    # Client credentials. No row-level security: a client authenticates by id before any
    # tenant context exists, so every admin query filters on tenant_id explicitly.
    op.create_table(
        "mcp_clients",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_mcp_clients_tenant_id_tenants"),
            nullable=False,
        ),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("scope", sa.String(8), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", name="fk_mcp_clients_created_by_users"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("scope IN ('read', 'write')", name="ck_mcp_clients_scope"),
    )
    op.create_index("ix_mcp_clients_tenant_id", "mcp_clients", ["tenant_id"])
    _grant("mcp_clients", "SELECT, INSERT, UPDATE")

    op.create_table(
        "mcp_proposals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_mcp_proposals_tenant_id_tenants"),
            nullable=False,
        ),
        sa.Column(
            "client_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("mcp_clients.id", name="fk_mcp_proposals_client_id_mcp_clients"),
            nullable=False,
        ),
        sa.Column("tool", sa.String(64), nullable=False),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="PENDING"),
        sa.Column(
            "spine_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("spines.id", name="fk_mcp_proposals_spine_id_spines"),
            nullable=False,
        ),
        sa.Column(
            "version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("spine_versions.id", name="fk_mcp_proposals_version_id_spine_versions"),
            nullable=False,
        ),
        sa.Column("row_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("expected_revision", sa.Integer(), nullable=True),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("proposal_hash", sa.String(64), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "decided_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", name="fk_mcp_proposals_decided_by_users"),
            nullable=True,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("failure_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "action IN ('ADD_ROW', 'UPDATE_ROW', 'DELETE_ROW')", name="ck_mcp_proposals_action"
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'EXECUTED', 'REJECTED', 'STALE', 'FAILED')",
            name="ck_mcp_proposals_status",
        ),
    )
    op.create_index("ix_mcp_proposals_tenant_id", "mcp_proposals", ["tenant_id"])
    op.create_index("ix_mcp_proposals_client_id", "mcp_proposals", ["client_id"])
    op.create_index("ix_mcp_proposals_spine_id", "mcp_proposals", ["spine_id"])

    op.execute("ALTER TABLE mcp_proposals ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE mcp_proposals FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON mcp_proposals "
        f"USING ({TENANT_PREDICATE}) WITH CHECK ({TENANT_PREDICATE})"
    )
    # The runtime role can insert and update decisions, but cannot delete proposals.
    _grant("mcp_proposals", "SELECT, INSERT, UPDATE")

    # Client calls have no user actor. Keep the append-only audit table and add client identity.
    op.alter_column(
        "audit_events",
        "actor_user_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=True,
    )
    op.add_column(
        "audit_events",
        sa.Column(
            "client_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("mcp_clients.id", name="fk_audit_events_client_id_mcp_clients"),
            nullable=True,
        ),
    )
    op.create_check_constraint(
        "ck_audit_events_actor_or_client",
        "audit_events",
        "actor_user_id IS NOT NULL OR client_id IS NOT NULL",
    )


def downgrade() -> None:
    op.drop_constraint("ck_audit_events_actor_or_client", "audit_events", type_="check")
    op.drop_constraint("fk_audit_events_client_id_mcp_clients", "audit_events", type_="foreignkey")
    op.drop_column("audit_events", "client_id")
    op.alter_column(
        "audit_events",
        "actor_user_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=False,
    )
    op.drop_table("mcp_proposals")
    op.drop_table("mcp_clients")
