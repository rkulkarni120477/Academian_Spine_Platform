"""Human review of agent proposals (Phase E approvals route, on the Phase F gate).

Rules follow the reference app/api/routes/approvals.py and services/mcp/proposals.py:
- Readers and approvers: CREATOR (owned spines) and ADMIN (any spine). Other roles are refused.
- Approval must present the exact change that was proposed. The governance gate checks this.
- A proposal can be approved once. A second approval is refused.
- Agents cannot approve. Approval runs on the human-approver engine only.

Known differences, recorded in DECISIONS-LOG.md:
- Rejection is recorded in `action_rejections` (migration 0013), written by the human-approver
  role. A rejected proposal cannot be approved, and an approved one cannot be rejected.
- The reference's status values (PENDING, APPROVED, EXECUTED, REJECTED, STALE, FAILED) are
  derived here as PENDING, APPROVED and EXECUTED only.
- The reference blocks a client credential's issuer from approving its own proposals. The target
  records the agent name, not a credential issuer, so this check does not apply yet.
"""

from __future__ import annotations

import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.agents.governance import EXECUTED_AUDIT_ACTION, GovernanceError
from spine_platform.agents.governance import approve as governance_approve
from spine_platform.agents.governance import reject as governance_reject
from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.spines.core import CoreActor, CoreError

READ_ROLES = frozenset({"CREATOR", "ADMIN"})
DECIDE_ROLES = frozenset({"CREATOR", "ADMIN"})
STATUSES = ("PENDING", "APPROVED", "EXECUTED", "REJECTED")


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def _owns_or_admin(session, actor: CoreActor, spine_id: str | None) -> bool:
    if "ADMIN" in actor.roles:
        return True
    if not spine_id:
        return False
    owner = session.execute(
        sa.text("SELECT created_by FROM spines WHERE id = CAST(:id AS uuid)"), {"id": spine_id}
    ).scalar_one_or_none()
    return owner == actor.user_id


_BASE = (
    "SELECT p.id, p.agent_name, p.action, p.resource_type, p.resource_id, p.change, "
    "p.proposal_hash, p.created_at, "
    "EXISTS (SELECT 1 FROM action_approvals a WHERE a.proposal_id = p.id) AS approved, "
    "EXISTS (SELECT 1 FROM action_rejections r WHERE r.proposal_id = p.id) AS rejected, "
    "EXISTS (SELECT 1 FROM audit_events e WHERE e.entity_id = p.id::text "
    "  AND e.action = :executed) AS executed "
    "FROM action_proposals p"
)


def _status(row) -> str:
    if row["executed"]:
        return "EXECUTED"
    if row["approved"]:
        return "APPROVED"
    if row["rejected"]:
        return "REJECTED"
    return "PENDING"


def list_proposals(engine: Engine, actor: CoreActor, status: str | None = None) -> list[dict]:
    if not actor.roles.intersection(READ_ROLES):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    if status is not None and status not in STATUSES:
        raise CoreError(422, "INVALID_INPUT", "unknown status")
    params: dict[str, Any] = {"executed": EXECUTED_AUDIT_ACTION}
    where = ""
    if "CREATOR" in actor.roles:
        where = (
            " WHERE p.change->>'spine_id' IN (SELECT id::text FROM spines WHERE created_by = :user)"
        )
        params["user"] = actor.user_id
    with _session(engine, actor) as session, session.begin():
        rows = session.execute(
            sa.text(_BASE + where + " ORDER BY p.created_at DESC"), params
        ).mappings()
        items = []
        for row in rows:
            item = {
                "proposal_id": str(row["id"]),
                "agent_name": row["agent_name"],
                "action": row["action"],
                "resource_type": row["resource_type"],
                "resource_id": row["resource_id"],
                "change": row["change"],
                "proposal_hash": row["proposal_hash"],
                "status": _status(row),
                "created_at": row["created_at"].isoformat(),
            }
            if status is None or item["status"] == status:
                items.append(item)
    return items


def approve_proposal(
    engine: Engine,
    human_engine: Engine,
    actor: CoreActor,
    proposal_id: uuid.UUID,
    change: dict[str, Any],
) -> dict[str, Any]:
    if not actor.roles.intersection(DECIDE_ROLES):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    with _session(engine, actor) as session, session.begin():
        row = (
            session.execute(
                sa.text(_BASE + " WHERE p.id = :id").bindparams(),
                {"id": proposal_id, "executed": EXECUTED_AUDIT_ACTION},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise CoreError(404, "NOT_FOUND", "not found")
        if not _owns_or_admin(session, actor, (row["change"] or {}).get("spine_id")):
            raise CoreError(403, "FORBIDDEN", "forbidden")
        if row["action"] == "MCP_WRITE" and (row["change"] or {}).get("requested_by") == str(
            actor.user_id
        ):
            raise CoreError(403, "SELF_APPROVAL", "the requester cannot approve their own change")
    if _status(row) != "PENDING":
        raise CoreError(409, "CONFLICT", "proposal is not pending approval")
    try:
        approval_id = governance_approve(
            human_engine,
            tenant_id=actor.tenant_id,
            approver_id=actor.user_id,
            proposal_id=proposal_id,
            approved_change=change,
        )
    except GovernanceError as exc:
        raise CoreError(exc.status_code, exc.code, exc.message) from exc
    return {"approval_id": str(approval_id), "proposal_id": str(proposal_id), "status": "APPROVED"}


def reject_proposal(
    engine: Engine,
    human_engine: Engine,
    actor: CoreActor,
    proposal_id: uuid.UUID,
    reason: str,
) -> dict[str, Any]:
    if not actor.roles.intersection(DECIDE_ROLES):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    clean = reason.strip()
    if not clean or len(clean) > 1000:
        raise CoreError(422, "INVALID_INPUT", "reason must be 1 to 1000 characters")
    with _session(engine, actor) as session, session.begin():
        row = (
            session.execute(
                sa.text(_BASE + " WHERE p.id = :id"),
                {"id": proposal_id, "executed": EXECUTED_AUDIT_ACTION},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise CoreError(404, "NOT_FOUND", "not found")
        if not _owns_or_admin(session, actor, (row["change"] or {}).get("spine_id")):
            raise CoreError(403, "FORBIDDEN", "forbidden")
    if _status(row) != "PENDING":
        raise CoreError(409, "CONFLICT", "proposal is not pending review")
    try:
        rejection_id = governance_reject(
            human_engine,
            tenant_id=actor.tenant_id,
            rejector_id=actor.user_id,
            proposal_id=proposal_id,
            reason=clean,
        )
    except GovernanceError as exc:
        raise CoreError(exc.status_code, exc.code, exc.message) from exc
    return {
        "rejection_id": str(rejection_id),
        "proposal_id": str(proposal_id),
        "status": "REJECTED",
    }


__all__ = ["approve_proposal", "list_proposals", "reject_proposal"]
