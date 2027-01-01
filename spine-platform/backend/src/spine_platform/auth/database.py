"""Database identity: opaque bearer tokens, multi-role membership and platform super administrators.

This is the runtime identity while SPINE_AUTH_PROVIDER is 'database' (the default). Cognito is kept
in the code and is used only when SPINE_AUTH_PROVIDER is 'cognito', which is the production
setting once Cognito is available. Passwords are scrypt hashes in local_credentials. A token is a
random 256-bit string; only its SHA-256 is stored, in identity_sessions. Authorization reads the roles
held in tenant_user_roles and the platform grant in platform_roles, so tokens carry no claims.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import uuid
from dataclasses import dataclass

import sqlalchemy as sa

from spine_platform.db.session import TenantContext

from .local import hash_password, verify_password
from .permissions import Actor, system_capabilities
from .service import TenantDenied
from .tokens import InvalidIdentity, VerifiedIdentity

PROVIDER_ENV = "SPINE_AUTH_PROVIDER"
PROVIDERS = ("database", "cognito")
TOKEN_TTL_SECONDS = 8 * 3600
# Highest privilege first. tenant_memberships.role keeps the primary (first) role.
# SUPER_ADMIN is derived from platform_roles in every tenant; it is never assigned inside a tenant.
TENANT_ROLES = ("SUPER_ADMIN", "ADMIN", "CREATOR", "SME_REVIEWER", "VIEWER")
ASSIGNABLE_ROLES = ("ADMIN", "CREATOR", "SME_REVIEWER", "VIEWER")
# A super administrator administers every tenant. Holding SUPER_ADMIN grants no content capability.
PLATFORM_CAPABILITIES = frozenset(
    {"admin.users.read", "admin.users.manage", "admin.platform.read"}
)
_DUMMY_HASH = hash_password("not-a-real-password")


def provider(environ=os.environ) -> str:
    value = environ.get(PROVIDER_ENV, "database")
    if value not in PROVIDERS:
        raise ValueError("SPINE_AUTH_PROVIDER must be 'database' or 'cognito'")
    if value == "database" and environ.get("SPINE_ENV") == "production":
        raise ValueError("Database authentication is not allowed in production; enable Cognito")
    return value


def database_enabled(environ=os.environ) -> bool:
    return provider(environ) == "database"


def primary_role(roles) -> str | None:
    return next((role for role in TENANT_ROLES if role in roles), None)


def capabilities_for(roles, is_platform_admin: bool) -> frozenset[str]:
    capabilities: set[str] = set()
    for role in roles:
        capabilities |= system_capabilities(role)
    if "SUPER_ADMIN" in roles:
        # Super Administrator has full access to every tenant: all tenant capabilities.
        for role in ("ADMIN", "CREATOR", "SME_REVIEWER", "VIEWER"):
            capabilities |= system_capabilities(role)
    if is_platform_admin or "SUPER_ADMIN" in roles:
        capabilities |= PLATFORM_CAPABILITIES
    return frozenset(capabilities)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class SessionTenant:
    tenant_id: uuid.UUID
    slug: str
    name: str
    roles: frozenset[str]


@dataclass(frozen=True)
class SessionUser:
    user_id: uuid.UUID
    email: str
    name: str
    is_platform_admin: bool
    tenants: tuple[SessionTenant, ...]


def _user_from(rows) -> SessionUser:
    first = rows[0]
    tenants = tuple(
        SessionTenant(
            row["tenant_id"],
            row["tenant_slug"],
            row["tenant_name"],
            frozenset(row["roles"] or ()),
        )
        for row in rows
        if row["tenant_id"] is not None
    )
    return SessionUser(
        first["user_id"],
        first["email"],
        first["name"],
        bool(first["is_platform_admin"]),
        tenants,
    )


def login(engine, email: str, password: str) -> SessionUser | None:
    """Return the user when the password matches, whatever tenants they may enter."""
    with engine.begin() as connection:
        rows = (
            connection.execute(
                sa.text("SELECT * FROM identity_login_lookup(:email)"), {"email": email}
            )
            .mappings()
            .all()
        )
    if not rows:
        verify_password(password, _DUMMY_HASH)  # equalise timing for unknown accounts
        return None
    if not verify_password(password, rows[0]["password_hash"]):
        return None
    return _user_from(rows)


def open_session(engine, user_id: uuid.UUID, token: str, tenant_scope=None) -> None:
    with engine.begin() as connection:
        connection.execute(
            sa.text("SELECT identity_session_create(:user, :hash, :ttl, :scope)"),
            {
                "user": user_id,
                "hash": token_hash(token),
                "ttl": TOKEN_TTL_SECONDS,
                "scope": tenant_scope,
            },
        )


def resolve(engine, token: str) -> SessionUser | None:
    with engine.begin() as connection:
        rows = (
            connection.execute(
                sa.text("SELECT * FROM identity_session_resolve(:hash)"),
                {"hash": token_hash(token)},
            )
            .mappings()
            .all()
        )
    return _user_from(rows) if rows else None


def revoke_hash(engine, digest: str) -> None:
    with engine.begin() as connection:
        connection.execute(sa.text("SELECT identity_session_revoke(:hash)"), {"hash": digest})


class DatabaseAuthenticator:
    """Same interface as AuthService: authenticate(token, host=, tenant_header=) -> (Actor, identity)."""

    def __init__(self, engine):
        self.engine = engine

    def authenticate(self, token, *, host=None, tenant_header):
        if not isinstance(token, str) or not 1 <= len(token) <= 256:
            raise InvalidIdentity()
        user = resolve(self.engine, token)
        if user is None:
            raise InvalidIdentity()
        if tenant_header is None:
            raise TenantDenied()
        try:
            selected = uuid.UUID(tenant_header)
        except (ValueError, TypeError, AttributeError) as exc:
            raise TenantDenied() from exc
        tenant = next((item for item in user.tenants if item.tenant_id == selected), None)
        if tenant is None or (not tenant.roles and not user.is_platform_admin):
            raise TenantDenied()
        # A Super Administrator carries every tenant role in each tenant, so the
        # role checks in the content services grant full access (see DECISIONS-LOG).
        roles = frozenset(tenant.roles)
        if "SUPER_ADMIN" in roles:
            roles = roles | frozenset(("ADMIN", "CREATOR", "SME_REVIEWER", "VIEWER"))
        actor = Actor(
            user_id=user.user_id,
            tenant_id=tenant.tenant_id,
            tenant_slug=tenant.slug,
            name=user.name,
            email=user.email,
            role=primary_role(tenant.roles) or "SUPER_ADMIN",
            capabilities=capabilities_for(tenant.roles, user.is_platform_admin),
            roles=roles,
            is_platform_admin=user.is_platform_admin,
        )
        identity = VerifiedIdentity(
            subject=str(user.user_id),
            tenant_ids=tuple(item.tenant_id for item in user.tenants),
            family_hash=token_hash(token),
        )
        return actor, identity

    def logout(self, actor, identity):
        revoke_hash(self.engine, identity.family_hash)


def actor_context(actor: Actor) -> TenantContext:
    return TenantContext(actor.tenant_id, actor.user_id)
