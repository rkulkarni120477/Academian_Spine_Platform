"""Audit writes for MCP calls and approval decisions. Rows go to the shared ``audit_events`` table.

Client calls have no user actor, so they set ``client_id`` and leave ``actor_user_id`` NULL.
Tokens, secrets and row payloads are never written here.
"""

from __future__ import annotations

import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.models import AuditEvent
from app.db.session import set_tenant_context
from app.services.identity import Principal
from app.services.mcp.models import McpClient

_CLIENT_INSERT = text(
    "INSERT INTO audit_events (id, tenant_id, actor_user_id, client_id, action, entity_type, "
    "entity_id, detail) VALUES (:id, :tenant, NULL, :client, :action, :entity_type, "
    ":entity_id, :detail)"
)


def audit_client_call(
    db: Session,
    client: McpClient,
    *,
    tool: str,
    outcome: str,
    entity_id: uuid.UUID | None = None,
) -> None:
    """Record one MCP tool call with tenant and client identity. Does not commit."""
    set_tenant_context(db, client.tenant_id)
    db.execute(
        _CLIENT_INSERT,
        {
            "id": uuid.uuid4(),
            "tenant": client.tenant_id,
            "client": client.id,
            "action": "mcp.tool_call",
            "entity_type": "mcp_client",
            "entity_id": entity_id or client.id,
            "detail": f"tool={tool[:64]} outcome={outcome[:32]}",
        },
    )


def audit_admin(
    db: Session,
    principal: Principal,
    *,
    action: str,
    client_id: uuid.UUID,
    detail: str,
) -> None:
    """Record a human admin action on a client credential. Does not commit."""
    db.add(
        AuditEvent(
            id=uuid.uuid4(),
            tenant_id=principal.tenant.id,
            actor_user_id=principal.user.id,
            action=action,
            entity_type="mcp_client",
            entity_id=client_id,
            detail=detail,
        )
    )


def audit_decision(
    db: Session,
    principal: Principal,
    *,
    action: str,
    proposal_id: uuid.UUID,
    detail: str,
) -> None:
    """Record a human approval decision or its execution outcome. Does not commit."""
    db.add(
        AuditEvent(
            id=uuid.uuid4(),
            tenant_id=principal.tenant.id,
            actor_user_id=principal.user.id,
            action=action,
            entity_type="mcp_proposal",
            entity_id=proposal_id,
            detail=detail[:2000],
        )
    )
