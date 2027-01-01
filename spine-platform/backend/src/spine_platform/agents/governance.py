"""Proposal, human approval and commit gate (Phase F slice 1).

- Agents write ActionProposal rows through the worker role. They never hold a database
  credential of their own; the tool layer in agents/tools.py binds the tenant.
- Only the human-approver role can insert ActionApproval (database trigger). The approval must
  bind the exact proposal hash and change, and the approver must be the transaction actor.
- commit_approved() is the only path to a change. It rechecks the approval, the proposal hash,
  the expected content revision and one-time execution, under a per-proposal advisory lock.
  Nothing else in this module mutates content.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession

ACTIONS = frozenset(
    {
        "GENERATE_VERSION",
        "UPDATE_ROWS",
        "DELETE_SOURCE",
        "ALIGN_CATALOGUE",
        "NORMALIZE_USMO",
        "MCP_WRITE",
    }
)
EXECUTED_AUDIT_ACTION = "PROPOSAL_EXECUTED"


class GovernanceError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class ProposalRef:
    id: uuid.UUID
    proposal_hash: str


def _canonical(change: dict[str, Any]) -> str:
    return json.dumps(change, sort_keys=True, separators=(",", ":"))


def propose(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    agent_name: str,
    action: str,
    resource_type: str,
    resource_id: str,
    expected_revision: int,
    change: dict[str, Any],
) -> ProposalRef:
    """Record what an agent wants to change. Writes nothing else."""
    if action not in ACTIONS:
        raise GovernanceError("INVALID_ACTION", "unknown proposal action", 422)
    if expected_revision < 0:
        raise GovernanceError("INVALID_REVISION", "expected revision must be >= 0", 422)
    proposal_id = uuid.uuid4()
    with (
        TenantSession(engine, scope=TenantContext(tenant_id, None)) as session,
        session.begin(),
    ):
        session.execute(
            sa.text(
                "INSERT INTO action_proposals (id, tenant_id, agent_name, action, resource_type, "
                "resource_id, expected_revision, change) VALUES (:id, :tenant, :agent, :action, "
                ":rtype, :rid, :rev, CAST(:change AS jsonb))"
            ),
            {
                "id": proposal_id,
                "tenant": tenant_id,
                "agent": agent_name,
                "action": action,
                "rtype": resource_type,
                "rid": resource_id,
                "rev": expected_revision,
                "change": _canonical(change),
            },
        )
        digest = session.execute(
            sa.text("SELECT proposal_hash FROM action_proposals WHERE id = :id"),
            {"id": proposal_id},
        ).scalar_one()
    return ProposalRef(proposal_id, digest)


def reject(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    rejector_id: uuid.UUID,
    proposal_id: uuid.UUID,
    reason: str,
) -> uuid.UUID:
    """Record a human rejection. Human-approver role only; refused once approved."""
    rejection_id = uuid.uuid4()
    with (
        TenantSession(engine, scope=TenantContext(tenant_id, rejector_id)) as session,
        session.begin(),
    ):
        proposal = (
            session.execute(
                sa.text("SELECT proposal_hash FROM action_proposals WHERE id = :id"),
                {"id": proposal_id},
            )
            .mappings()
            .one_or_none()
        )
        if proposal is None:
            raise GovernanceError("NOT_FOUND", "not found", 404)
        session.execute(
            sa.text(
                "INSERT INTO action_rejections (id, tenant_id, proposal_id, proposal_hash, "
                "rejected_by, reason) VALUES (:id, :tenant, :proposal, :hash, :rejector, :reason)"
            ),
            {
                "id": rejection_id,
                "tenant": tenant_id,
                "proposal": proposal_id,
                "hash": proposal["proposal_hash"],
                "rejector": rejector_id,
                "reason": reason,
            },
        )
    return rejection_id


def approve(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    approver_id: uuid.UUID,
    proposal_id: uuid.UUID,
    approved_change: dict[str, Any],
) -> uuid.UUID:
    """Record a human approval of the exact change. Runs on the human-approver role only."""
    approval_id = uuid.uuid4()
    with (
        TenantSession(engine, scope=TenantContext(tenant_id, approver_id)) as session,
        session.begin(),
    ):
        proposal = (
            session.execute(
                sa.text(
                    "SELECT proposal_hash FROM action_proposals WHERE id = :id "
                    "AND change = CAST(:change AS jsonb)"
                ),
                {"id": proposal_id, "change": _canonical(approved_change)},
            )
            .mappings()
            .one_or_none()
        )
        if proposal is None:
            raise GovernanceError(
                "APPROVAL_MISMATCH",
                "approval must match the exact proposal change",
                409,
            )
        session.execute(
            sa.text(
                "INSERT INTO action_approvals (id, tenant_id, proposal_id, proposal_hash, "
                "approved_by, actor_kind, approved_change) VALUES (:id, :tenant, :proposal, "
                ":hash, :approver, 'HUMAN', CAST(:change AS jsonb))"
            ),
            {
                "id": approval_id,
                "tenant": tenant_id,
                "proposal": proposal_id,
                "hash": proposal["proposal_hash"],
                "approver": approver_id,
                "change": _canonical(approved_change),
            },
        )
    return approval_id


def commit_approved(
    engine: Engine,
    *,
    tenant_id: uuid.UUID,
    proposal_id: uuid.UUID,
    current_revision: int,
    apply: Callable[[Any, dict[str, Any]], None],
    actor_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Apply an approved change exactly once. Refuses anything not approved as recorded.

    ``actor_id`` is the human who performs the apply. Trigger checks compare created_by and
    decided_by against it, so a human apply must pass it.
    """
    with (
        TenantSession(engine, scope=TenantContext(tenant_id, actor_id)) as session,
        session.begin(),
    ):
        # Serialise commits for one proposal; the lock releases at transaction end.
        session.execute(
            sa.text("SELECT pg_advisory_xact_lock(hashtextextended(CAST(:id AS text), 0))"),
            {"id": str(proposal_id)},
        )
        row = (
            session.execute(
                sa.text(
                    "SELECT p.change, p.expected_revision, p.proposal_hash, "
                    "a.proposal_hash AS approved_hash, a.approved_change "
                    "FROM action_proposals p "
                    "LEFT JOIN action_approvals a ON a.proposal_id = p.id "
                    "AND a.tenant_id = p.tenant_id WHERE p.id = :id"
                ),
                {"id": proposal_id},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise GovernanceError("NOT_FOUND", "not found", 404)
        if row["approved_hash"] is None:
            raise GovernanceError("NOT_APPROVED", "no human approval for this proposal", 409)
        if row["approved_hash"] != row["proposal_hash"] or (
            _canonical(row["approved_change"]) != _canonical(row["change"])
        ):
            raise GovernanceError("APPROVAL_STALE", "approval does not match the proposal", 409)
        if row["expected_revision"] != current_revision:
            raise GovernanceError("REVISION_CONFLICT", "content changed since proposal", 409)
        executed = session.execute(
            sa.text(
                "SELECT 1 FROM audit_events WHERE entity_type = 'action_proposal' "
                "AND entity_id = :id AND action = :action LIMIT 1"
            ),
            {"id": str(proposal_id), "action": EXECUTED_AUDIT_ACTION},
        ).first()
        if executed is not None:
            raise GovernanceError("ALREADY_EXECUTED", "proposal was already executed", 409)
        change = row["change"]
        apply(session, change)
        session.execute(
            sa.text(
                "INSERT INTO audit_events (id, tenant_id, action, entity_type, entity_id, "
                "details) VALUES (:id, :tenant, :action, 'action_proposal', :entity, "
                "CAST(:details AS jsonb))"
            ),
            {
                "id": uuid.uuid4(),
                "tenant": tenant_id,
                "action": EXECUTED_AUDIT_ACTION,
                "entity": str(proposal_id),
                "details": json.dumps({"revision": current_revision}),
            },
        )
    return change
