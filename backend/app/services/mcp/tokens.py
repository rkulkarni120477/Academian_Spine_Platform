"""MCP client credentials: admin-issued per tenant, scoped read or write, short-lived, revocable.

Token format: ``mcp_<client-id-hex>.<secret>``. The client id is public and selects the row.
Only the SHA-256 of the full token is stored, and the plaintext is returned once, at issuance.
Scope is fixed at issuance. Writes never run on the token alone (see ``proposals``).
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import MembershipRole, Tenant
from app.db.session import set_tenant_context
from app.services.identity import Principal
from app.services.mcp.audit import audit_admin
from app.services.mcp.errors import McpAuthError, McpForbidden, McpInvalid, McpNotFound
from app.services.mcp.models import McpClient, McpProposal

TOKEN_PREFIX = "mcp_"
SCOPES: frozenset[str] = frozenset({"read", "write"})
PENDING = "PENDING"
MAX_NAME_CHARS = 120


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _parse_client_id(token: str) -> uuid.UUID:
    if not token.startswith(TOKEN_PREFIX):
        raise McpAuthError("invalid credentials")
    head, sep, secret = token[len(TOKEN_PREFIX) :].partition(".")
    if not sep or not secret:
        raise McpAuthError("invalid credentials")
    try:
        return uuid.UUID(hex=head)
    except ValueError as exc:
        raise McpAuthError("invalid credentials") from exc


def issue_client(
    db: Session,
    *,
    principal: Principal,
    settings: Settings,
    name: str,
    scope: str,
    now: datetime | None = None,
) -> tuple[McpClient, str]:
    """Create a client credential for the caller's tenant. Only an ADMIN may call this."""
    if principal.membership.role != MembershipRole.ADMIN:
        raise McpForbidden("forbidden")
    clean_name = name.strip()
    if not clean_name or len(clean_name) > MAX_NAME_CHARS:
        raise McpInvalid(f"name must be 1 to {MAX_NAME_CHARS} characters")
    if scope not in SCOPES:
        raise McpInvalid("scope must be read or write")

    set_tenant_context(db, principal.tenant.id)
    client_id = uuid.uuid4()
    token = f"{TOKEN_PREFIX}{client_id.hex}.{secrets.token_urlsafe(32)}"
    issued = now or datetime.now(UTC)
    client = McpClient(
        id=client_id,
        tenant_id=principal.tenant.id,
        name=clean_name,
        scope=scope,
        token_hash=hash_token(token),
        created_by=principal.user.id,
        created_at=issued,
        expires_at=issued + timedelta(minutes=settings.mcp_token_ttl_minutes),
    )
    db.add(client)
    db.flush()
    audit_admin(
        db, principal, action="mcp_client.issue", client_id=client.id, detail=f"scope={scope}"
    )
    db.commit()
    return client, token


def authenticate_client(db: Session, token: str, now: datetime | None = None) -> McpClient:
    """Resolve a bearer token to an active client. Raises ``McpAuthError`` on any failure."""
    client_id = _parse_client_id(token)
    client = db.get(McpClient, client_id)
    if client is None or not hmac.compare_digest(client.token_hash, hash_token(token)):
        raise McpAuthError("invalid credentials")

    current = now or datetime.now(UTC)
    if client.revoked_at is not None or client.expires_at <= current:
        raise McpAuthError("invalid credentials")
    tenant_active = db.scalar(select(Tenant.is_active).where(Tenant.id == client.tenant_id))
    if tenant_active is not True:
        raise McpAuthError("invalid credentials")

    client.last_used_at = current
    db.commit()
    return client


def list_clients(db: Session, principal: Principal) -> list[McpClient]:
    if principal.membership.role != MembershipRole.ADMIN:
        raise McpForbidden("forbidden")
    set_tenant_context(db, principal.tenant.id)
    return list(
        db.scalars(
            select(McpClient)
            .where(McpClient.tenant_id == principal.tenant.id)
            .order_by(McpClient.created_at)
        ).all()
    )


def revoke_client(db: Session, principal: Principal, client_id: uuid.UUID) -> McpClient:
    """Revoke a credential immediately. Its still-pending proposals are rejected, not executed."""
    if principal.membership.role != MembershipRole.ADMIN:
        raise McpForbidden("forbidden")
    set_tenant_context(db, principal.tenant.id)
    client = db.scalar(
        select(McpClient).where(
            McpClient.id == client_id, McpClient.tenant_id == principal.tenant.id
        )
    )
    if client is None:
        raise McpNotFound("not found")
    if client.revoked_at is None:
        client.revoked_at = datetime.now(UTC)
        db.execute(
            update(McpProposal)
            .where(
                McpProposal.client_id == client.id,
                McpProposal.tenant_id == principal.tenant.id,
                McpProposal.status == PENDING,
            )
            .values(status="REJECTED", failure_reason="client credential revoked")
        )
        audit_admin(db, principal, action="mcp_client.revoke", client_id=client.id, detail="")
        db.commit()
    return client
