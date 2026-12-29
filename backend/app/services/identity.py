"""Authentication, sessions, and membership checks.

Login verifies the password first, then requires an active membership in the
requested tenant. Every failure returns the same generic error, so callers cannot
tell an unknown email from a wrong password or a missing membership.
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import (
    AccessClaims,
    TokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.db.models import AuthSession, MembershipRole, Tenant, TenantMembership, User
from app.db.session import set_tenant_context


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    """A real bcrypt hash of a random value, so unknown emails cost one full verify."""
    return hash_password(secrets.token_urlsafe(24), rounds=settings_rounds())


def settings_rounds() -> int:
    return get_settings().bcrypt_rounds


class AuthenticationFailed(Exception):
    """Raised for every login failure. The message is deliberately generic."""


class AccessDenied(Exception):
    """Raised when a valid token is not allowed for this tenant or role."""


@dataclass(frozen=True)
class Principal:
    user: User
    tenant: Tenant
    membership: TenantMembership
    session_id: uuid.UUID


@dataclass(frozen=True)
class IssuedToken:
    token: str
    expires_at: datetime


def login(
    db: Session,
    *,
    settings: Settings,
    tenant_slug: str,
    email: str,
    password: str,
    now: datetime | None = None,
) -> IssuedToken:
    tenant = db.scalar(select(Tenant).where(Tenant.slug == tenant_slug, Tenant.is_active.is_(True)))
    user = db.scalar(select(User).where(User.email == email.strip().lower()))

    stored_hash = user.password_hash if user and user.is_active else None
    password_ok = (
        verify_password(password, stored_hash or _dummy_hash()) and stored_hash is not None
    )

    if tenant is None or not password_ok or user is None:
        raise AuthenticationFailed("invalid credentials")

    set_tenant_context(db, tenant.id)
    membership = db.scalar(
        select(TenantMembership).where(
            TenantMembership.tenant_id == tenant.id,
            TenantMembership.user_id == user.id,
            TenantMembership.is_active.is_(True),
        )
    )
    if membership is None:
        raise AuthenticationFailed("invalid credentials")

    issued_at = now or datetime.now(UTC)
    session_row = AuthSession(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        user_id=user.id,
        expires_at=issued_at + timedelta(minutes=settings.auth_token_ttl_minutes),
    )
    db.add(session_row)
    db.flush()

    token, expires_at = create_access_token(
        settings=settings,
        user_id=user.id,
        tenant_id=tenant.id,
        session_id=session_row.id,
        now=issued_at,
    )
    db.commit()
    return IssuedToken(token=token, expires_at=expires_at)


def resolve_principal(
    db: Session,
    *,
    settings: Settings,
    token: str,
    requested_tenant_id: uuid.UUID,
    now: datetime | None = None,
) -> Principal:
    """Validate a bearer token and return the caller's identity in one tenant.

    The token's tenant must equal the requested tenant. The session must be live.
    The membership must still be active.
    """
    try:
        claims: AccessClaims = decode_access_token(settings=settings, token=token)
    except TokenError as exc:
        raise AuthenticationFailed("invalid credentials") from exc

    if claims.tenant_id != requested_tenant_id:
        raise AccessDenied("token is not valid for this tenant")

    set_tenant_context(db, requested_tenant_id)
    current = now or datetime.now(UTC)

    session_row = db.scalar(select(AuthSession).where(AuthSession.id == claims.session_id))
    if (
        session_row is None
        or session_row.revoked_at is not None
        or session_row.expires_at <= current
        or session_row.user_id != claims.user_id
    ):
        raise AuthenticationFailed("invalid credentials")

    user = db.get(User, claims.user_id)
    tenant = db.get(Tenant, requested_tenant_id)
    if user is None or not user.is_active or tenant is None or not tenant.is_active:
        raise AuthenticationFailed("invalid credentials")

    membership = db.scalar(
        select(TenantMembership).where(
            TenantMembership.tenant_id == requested_tenant_id,
            TenantMembership.user_id == user.id,
            TenantMembership.is_active.is_(True),
        )
    )
    if membership is None:
        raise AccessDenied("no active membership in this tenant")

    return Principal(
        user=user,
        tenant=tenant,
        membership=membership,
        session_id=session_row.id,
    )


def revoke_session(db: Session, *, tenant_id: uuid.UUID, session_id: uuid.UUID) -> None:
    set_tenant_context(db, tenant_id)
    session_row = db.scalar(select(AuthSession).where(AuthSession.id == session_id))
    if session_row is not None and session_row.revoked_at is None:
        session_row.revoked_at = datetime.now(UTC)
    db.commit()


def require_role(principal: Principal, allowed: frozenset[MembershipRole]) -> None:
    """Deny by default: the role must be explicitly listed."""
    if principal.membership.role not in allowed:
        raise AccessDenied("role is not permitted for this action")
