"""Tenant user directory. Read-only. Never returns password hashes."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import MembershipRole, TenantMembership, User
from app.db.session import set_tenant_context
from app.services.identity import Principal


@dataclass(frozen=True)
class DirectoryUser:
    id: uuid.UUID
    name: str
    email: str
    role: MembershipRole
    is_active: bool


def list_directory_users(
    db: Session,
    principal: Principal,
    *,
    role: MembershipRole | None = None,
    include_inactive: bool = False,
) -> list[DirectoryUser]:
    """List the users of the caller's tenant.

    Inactive users (inactive membership or inactive account) are returned only when
    ``include_inactive`` is set, and the caller must be ADMIN for that.
    """
    if include_inactive and principal.membership.role != MembershipRole.ADMIN:
        raise PermissionError("include_inactive requires ADMIN")
    set_tenant_context(db, principal.tenant.id)
    stmt = (
        select(User, TenantMembership)
        .join(TenantMembership, TenantMembership.user_id == User.id)
        .where(TenantMembership.tenant_id == principal.tenant.id)
        .order_by(User.name, User.email)
    )
    if not include_inactive:
        stmt = stmt.where(TenantMembership.is_active.is_(True), User.is_active.is_(True))
    if role is not None:
        stmt = stmt.where(TenantMembership.role == role)
    rows = db.execute(stmt).all()
    return [
        DirectoryUser(
            id=user.id,
            name=user.name,
            email=user.email,
            role=membership.role,
            is_active=bool(membership.is_active and user.is_active),
        )
        for user, membership in rows
    ]
