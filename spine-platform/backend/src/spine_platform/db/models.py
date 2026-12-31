"""Target ownership metadata and governed records; never create authority IDs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .schema import LEGACY, TENANT_TABLES, legacy_metadata


class Base(DeclarativeBase):
    metadata = legacy_metadata()


class Tenant(Base):
    __tablename__ = "tenants"
    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    slug: Mapped[str] = mapped_column(sa.String(100), unique=True)
    name: Mapped[str] = mapped_column(sa.String(255))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=sa.true())
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )


class TenantMembership(Base):
    __tablename__ = "tenant_memberships"
    __table_args__ = (
        sa.CheckConstraint(
            "role IN ('CREATOR','SME_REVIEWER','ADMIN','VIEWER')", name="ck_membership_role"
        ),
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        sa.ForeignKey("tenants.id", ondelete="RESTRICT"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        sa.ForeignKey("users.id", ondelete="RESTRICT"), primary_key=True
    )
    role: Mapped[str] = mapped_column(sa.String(32))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=sa.true())
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )


class ActionProposal(Base):
    __tablename__ = "action_proposals"
    __table_args__ = (
        sa.UniqueConstraint("tenant_id", "id", "proposal_hash", name="uq_proposal_exact"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("expected_revision >= 0", name="ck_proposal_revision"),
        sa.CheckConstraint(
            "action IN ('GENERATE_VERSION','UPDATE_ROWS','DELETE_SOURCE',"
            "'ALIGN_CATALOGUE','NORMALIZE_USMO')",
            name="ck_proposal_action",
        ),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID)
    agent_name: Mapped[str] = mapped_column(sa.String(100))
    action: Mapped[str] = mapped_column(sa.String(40))
    resource_type: Mapped[str] = mapped_column(sa.String(100))
    resource_id: Mapped[str] = mapped_column(sa.String(100))
    expected_revision: Mapped[int] = mapped_column()
    change: Mapped[dict[str, Any]] = mapped_column(JSONB)
    proposal_hash: Mapped[str] = mapped_column(sa.String(64), server_default=sa.FetchedValue())
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )


class ActionApproval(Base):
    __tablename__ = "action_approvals"
    __table_args__ = (
        sa.ForeignKeyConstraint(
            ["tenant_id", "proposal_id", "proposal_hash"],
            ["action_proposals.tenant_id", "action_proposals.id", "action_proposals.proposal_hash"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["tenant_memberships.tenant_id", "tenant_memberships.user_id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "proposal_id", name="uq_one_approval_per_proposal"),
        sa.CheckConstraint("actor_kind = 'HUMAN'", name="ck_human_only_approval"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID)
    proposal_id: Mapped[uuid.UUID] = mapped_column(UUID)
    proposal_hash: Mapped[str] = mapped_column(sa.String(64))
    approved_by: Mapped[uuid.UUID] = mapped_column(UUID)
    actor_kind: Mapped[str] = mapped_column(sa.String(10))
    approved_change: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )


# Preserve every legacy column. Ownership extends storage, never the 14-column export.
for _name in sorted(TENANT_TABLES):
    _table = Base.metadata.tables[_name]
    _table.append_column(sa.Column("tenant_id", UUID, nullable=False))
    _table.append_constraint(
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT")
    )

# Reflect tenant-local natural uniqueness and cross-tenant FK protection in Core
# metadata as well as SQL. Migrations remain the only supported DDL path.
for _name in sorted(TENANT_TABLES):
    _table = Base.metadata.tables[_name]
    for _constraint in list(_table.constraints):
        if isinstance(_constraint, sa.UniqueConstraint) and "tenant_id" not in _constraint.columns:
            _columns = [column.name for column in _constraint.columns]
            _table.constraints.remove(_constraint)
            _table.append_constraint(
                sa.UniqueConstraint("tenant_id", *_columns, name=_constraint.name)
            )
    for _index in list(_table.indexes):
        if _index.unique:
            _table.indexes.remove(_index)
            sa.Index(
                _index.name,
                _table.c.tenant_id,
                *_index.expressions,
                unique=True,
                **dict(_index.dialect_kwargs),
            )
    for _number, _fk in enumerate(LEGACY["tables"][_name]["foreign_keys"]):
        _target = _fk["target"][0].split(".")[0]
        if _target in TENANT_TABLES:
            _destinations = [_target + ".tenant_id", *_fk["target"]]
        elif _target == "users":
            _destinations = ["tenant_memberships.tenant_id", "tenant_memberships.user_id"]
        else:
            continue
        _new_fk = sa.ForeignKeyConstraint(
            ["tenant_id", *_fk["columns"]],
            _destinations,
            name=f"fk_{_name}_tenant_{_number}",
            ondelete=_fk["ondelete"],
        )
        if _fk["ondelete"] == "SET NULL":
            _new_fk.info["set_null_columns"] = _fk["columns"]
        _table.append_constraint(_new_fk)
    _table.append_constraint(
        sa.UniqueConstraint(
            "tenant_id", *[c.name for c in _table.primary_key.columns], name=f"uq_{_name}_tenant_pk"
        )
    )


class AuditEvent(Base):
    # Existing reference audit table extended with tenant ownership, not duplicated.
    __table__ = Base.metadata.tables["audit_events"]


class User(Base):
    __table__ = Base.metadata.tables["users"]


# Cognito subjects are opaque, not application UUIDs (Phase D / 0003).
User.__table__.c.cognito_sub.type = sa.Text()


class IdentityTokenRevocation(Base):
    """Global identity state; runtime access is only through narrow SQL functions."""

    __tablename__ = "identity_token_revocations"
    __table_args__ = (sa.CheckConstraint("family_hash ~ '^[0-9a-f]{64}$'"),)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID, sa.ForeignKey("users.id", ondelete="RESTRICT"), primary_key=True
    )
    family_hash: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    revoked_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
