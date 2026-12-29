"""Agent-write proposals and human decisions (ADR-006, AD-7, phase-1 decision 4).

Flow:
1. A write-scoped client calls ``propose_*``. This stores a PENDING proposal with a
   before/after payload and a hash. Nothing else changes.
2. A human (CREATOR who owns the Spine, or ADMIN) reviews the list and calls ``approve``
   with the exact hash shown to them. The approval is committed first, as a durable record.
3. The write runs through the same authoring service as the REST API. It rechecks
   the version is still editable and the row revision still matches. If not, the
   proposal becomes STALE and a new proposal and approval are required.

No code in this module approves, publishes or mints identifiers on its own.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import MembershipRole, Spine, SpineRow, SpineVersion
from app.db.session import set_tenant_context
from app.services.identity import Principal
from app.services.mcp.audit import audit_client_call, audit_decision
from app.services.mcp.errors import McpConflict, McpForbidden, McpInvalid, McpNotFound
from app.services.mcp.models import McpClient, McpProposal
from app.services.spine import authoring
from app.services.spine.authoring import (
    WRITABLE_STATUSES,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    SpineError,
)
from app.services.spine.contract import (
    FIELD_TO_HEADER,
    HEADER_TO_FIELD,
    ContractViolation,
    validate_field_write,
)

ADD_ROW = "ADD_ROW"
UPDATE_ROW = "UPDATE_ROW"
DELETE_ROW = "DELETE_ROW"
PENDING = "PENDING"
APPROVED = "APPROVED"
EXECUTED = "EXECUTED"
REJECTED = "REJECTED"
STALE = "STALE"
FAILED = "FAILED"
MAX_NOTE_CHARS = 1000


def _digest(value: dict[str, Any]) -> str:
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_hash(
    *,
    action: str,
    spine_id: uuid.UUID,
    version_id: uuid.UUID,
    row_id: uuid.UUID | None,
    expected_revision: int | None,
    payload: Mapping[str, Any],
) -> str:
    return _digest(
        {
            "action": action,
            "spine_id": str(spine_id),
            "version_id": str(version_id),
            "row_id": str(row_id) if row_id else None,
            "expected_revision": expected_revision,
            "payload": dict(payload),
        }
    )


def _require_write_scope(client: McpClient) -> None:
    if client.scope != "write":
        raise McpForbidden("this credential is read-only")


def _normalize_headers(headers: Mapping[str, str]) -> dict[str, str]:
    """Validate CSV-header keyed values against the 14-column contract. Adds no new columns."""
    if not headers:
        raise McpInvalid("at least one column is required")
    clean: dict[str, str] = {}
    for header, raw in headers.items():
        if header not in HEADER_TO_FIELD:
            raise McpInvalid(f"unknown column '{header}'")
        if not isinstance(raw, str):
            raise McpInvalid(f"{header} must be a string")
        try:
            clean[header] = validate_field_write(HEADER_TO_FIELD[header], raw)
        except ContractViolation as exc:
            raise McpInvalid(str(exc)) from exc
    return clean


def _load_target(
    db: Session, client: McpClient, spine_id: uuid.UUID, version_id: uuid.UUID
) -> tuple[Spine, SpineVersion]:
    set_tenant_context(db, client.tenant_id)
    spine = db.scalar(select(Spine).where(Spine.id == spine_id))
    if spine is None:
        raise McpNotFound("not found")
    version = db.scalar(
        select(SpineVersion).where(SpineVersion.id == version_id, SpineVersion.spine_id == spine.id)
    )
    if version is None:
        raise McpNotFound("not found")
    if version.status not in WRITABLE_STATUSES:
        raise McpConflict("version is not editable in its current status")
    return spine, version


def _store(
    db: Session,
    client: McpClient,
    *,
    tool: str,
    action: str,
    spine_id: uuid.UUID,
    version_id: uuid.UUID,
    row_id: uuid.UUID | None,
    expected_revision: int | None,
    payload: dict[str, Any],
) -> McpProposal:
    proposal = McpProposal(
        id=uuid.uuid4(),
        tenant_id=client.tenant_id,
        client_id=client.id,
        tool=tool,
        action=action,
        status=PENDING,
        spine_id=spine_id,
        version_id=version_id,
        row_id=row_id,
        expected_revision=expected_revision,
        payload=payload,
        proposal_hash=compute_hash(
            action=action,
            spine_id=spine_id,
            version_id=version_id,
            row_id=row_id,
            expected_revision=expected_revision,
            payload=payload,
        ),
    )
    db.add(proposal)
    db.flush()
    audit_client_call(db, client, tool=tool, outcome="proposed", entity_id=proposal.id)
    db.commit()
    return proposal


def _load_row(db: Session, version: SpineVersion, row_id: uuid.UUID) -> SpineRow:
    row = db.scalar(
        select(SpineRow).where(SpineRow.id == row_id, SpineRow.version_id == version.id)
    )
    if row is None:
        raise McpNotFound("not found")
    return row


def propose_add(
    db: Session,
    client: McpClient,
    *,
    spine_id: uuid.UUID,
    version_id: uuid.UUID,
    headers: Mapping[str, str],
) -> McpProposal:
    _require_write_scope(client)
    _, version = _load_target(db, client, spine_id, version_id)
    clean = _normalize_headers(headers)
    if not clean.get("Course_ID_National", "").strip():
        raise McpInvalid("Course_ID_National is required")
    payload = {"before": None, "after": clean, "changes": clean}
    return _store(
        db,
        client,
        tool="propose_row_add",
        action=ADD_ROW,
        spine_id=spine_id,
        version_id=version.id,
        row_id=None,
        expected_revision=None,
        payload=payload,
    )


def propose_update(
    db: Session,
    client: McpClient,
    *,
    spine_id: uuid.UUID,
    version_id: uuid.UUID,
    row_id: uuid.UUID,
    expected_revision: int,
    changes: Mapping[str, str],
) -> McpProposal:
    _require_write_scope(client)
    _, version = _load_target(db, client, spine_id, version_id)
    row = _load_row(db, version, row_id)
    if row.content_revision != expected_revision:
        raise McpConflict("row changed since it was read; reload and propose again")
    clean = _normalize_headers(changes)
    if "Course_ID_National" in clean and not clean["Course_ID_National"].strip():
        raise McpInvalid("Course_ID_National cannot be empty")
    before = {h: str(getattr(row, HEADER_TO_FIELD[h])) for h in clean}
    payload = {"before": before, "after": clean, "changes": clean}
    return _store(
        db,
        client,
        tool="propose_row_update",
        action=UPDATE_ROW,
        spine_id=spine_id,
        version_id=version.id,
        row_id=row.id,
        expected_revision=expected_revision,
        payload=payload,
    )


def propose_delete(
    db: Session,
    client: McpClient,
    *,
    spine_id: uuid.UUID,
    version_id: uuid.UUID,
    row_id: uuid.UUID,
    expected_revision: int,
) -> McpProposal:
    _require_write_scope(client)
    _, version = _load_target(db, client, spine_id, version_id)
    row = _load_row(db, version, row_id)
    if row.content_revision != expected_revision:
        raise McpConflict("row changed since it was read; reload and propose again")
    before = {h: str(getattr(row, f)) for f, h in FIELD_TO_HEADER.items()}
    payload = {"before": before, "after": None, "changes": {}}
    return _store(
        db,
        client,
        tool="propose_row_delete",
        action=DELETE_ROW,
        spine_id=spine_id,
        version_id=version.id,
        row_id=row.id,
        expected_revision=expected_revision,
        payload=payload,
    )


def proposal_to_dict(proposal: McpProposal) -> dict[str, Any]:
    return {
        "proposal_id": str(proposal.id),
        "tool": proposal.tool,
        "action": proposal.action,
        "status": proposal.status,
        "spine_id": str(proposal.spine_id),
        "version_id": str(proposal.version_id),
        "row_id": str(proposal.row_id) if proposal.row_id else None,
        "expected_revision": proposal.expected_revision,
        "proposal_hash": proposal.proposal_hash,
        "payload": proposal.payload,
        "created_at": proposal.created_at.isoformat(),
        "decided_at": proposal.decided_at.isoformat() if proposal.decided_at else None,
        "failure_reason": proposal.failure_reason,
    }


def get_client_proposal(db: Session, client: McpClient, proposal_id: uuid.UUID) -> McpProposal:
    """A client sees only its own proposals."""
    set_tenant_context(db, client.tenant_id)
    proposal = db.scalar(
        select(McpProposal).where(
            McpProposal.id == proposal_id,
            McpProposal.client_id == client.id,
            McpProposal.tenant_id == client.tenant_id,
        )
    )
    if proposal is None:
        raise McpNotFound("not found")
    return proposal


def list_proposals(db: Session, principal: Principal, status: str | None) -> list[McpProposal]:
    """Proposals in the caller's tenant that the caller may act on as a writer of the Spine."""
    set_tenant_context(db, principal.tenant.id)
    query = (
        select(McpProposal, Spine)
        .join(Spine, Spine.id == McpProposal.spine_id)
        .where(McpProposal.tenant_id == principal.tenant.id)
        .order_by(McpProposal.created_at)
    )
    if status is not None:
        query = query.where(McpProposal.status == status)
    out: list[McpProposal] = []
    for proposal, spine in db.execute(query).all():
        if principal.membership.role == MembershipRole.ADMIN or (
            principal.membership.role == MembershipRole.CREATOR
            and spine.created_by == principal.user.id
        ):
            out.append(proposal)
    return out


def _load_for_decision(
    db: Session, principal: Principal, proposal_id: uuid.UUID, proposal_hash: str
) -> tuple[McpProposal, Spine, McpClient]:
    set_tenant_context(db, principal.tenant.id)
    proposal = db.scalar(
        select(McpProposal)
        .where(McpProposal.id == proposal_id, McpProposal.tenant_id == principal.tenant.id)
        .with_for_update()
    )
    if proposal is None:
        raise McpNotFound("not found")
    if proposal.status != PENDING:
        raise McpConflict("proposal is not pending")

    # The approver must confirm the exact content they reviewed, and the stored hash must
    # still match its payload.
    recomputed = compute_hash(
        action=proposal.action,
        spine_id=proposal.spine_id,
        version_id=proposal.version_id,
        row_id=proposal.row_id,
        expected_revision=proposal.expected_revision,
        payload=proposal.payload,
    )
    if recomputed != proposal.proposal_hash or proposal_hash != proposal.proposal_hash:
        raise McpConflict("proposal content does not match the hash you reviewed")

    spine = db.scalar(select(Spine).where(Spine.id == proposal.spine_id))
    if spine is None:
        raise McpNotFound("not found")
    client = db.get(McpClient, proposal.client_id)
    if client is None:
        raise McpNotFound("not found")
    return proposal, spine, client


def _check_writer(principal: Principal, spine: Spine) -> None:
    try:
        authoring.require_writer(principal, spine)
    except ForbiddenError as exc:
        raise McpForbidden("forbidden") from exc


def approve(
    db: Session,
    principal: Principal,
    *,
    proposal_id: uuid.UUID,
    proposal_hash: str,
    note: str,
) -> McpProposal:
    """Human approval, then execution. Only a human principal reaches this function."""
    clean_note = note.strip()
    if len(clean_note) > MAX_NOTE_CHARS:
        raise McpInvalid(f"note must be at most {MAX_NOTE_CHARS} characters")
    proposal, spine, client = _load_for_decision(db, principal, proposal_id, proposal_hash)
    _check_writer(principal, spine)
    # Separation: the person who issued the credential cannot approve what it proposes.
    if client.created_by == principal.user.id:
        raise McpForbidden("the issuer of a client credential cannot approve its proposals")

    # Durable approval record first, so a crash after this point cannot lose the decision.
    proposal.status = APPROVED
    proposal.decided_by = principal.user.id
    proposal.decided_at = datetime.now(UTC)
    proposal.decision_note = clean_note
    audit_decision(
        db, principal, action="approval.approve", proposal_id=proposal.id, detail=proposal.action
    )
    db.commit()

    return _execute(db, principal, proposal, spine)


def reject(
    db: Session,
    principal: Principal,
    *,
    proposal_id: uuid.UUID,
    proposal_hash: str,
    note: str,
) -> McpProposal:
    clean_note = note.strip()
    if len(clean_note) > MAX_NOTE_CHARS:
        raise McpInvalid(f"note must be at most {MAX_NOTE_CHARS} characters")
    proposal, spine, _client = _load_for_decision(db, principal, proposal_id, proposal_hash)
    _check_writer(principal, spine)
    proposal.status = REJECTED
    proposal.decided_by = principal.user.id
    proposal.decided_at = datetime.now(UTC)
    proposal.decision_note = clean_note
    audit_decision(
        db, principal, action="approval.reject", proposal_id=proposal.id, detail=proposal.action
    )
    db.commit()
    return proposal


def _execute(db: Session, principal: Principal, proposal: McpProposal, spine: Spine) -> McpProposal:
    """Run the approved write through the domain services, which recheck all state."""
    version = db.scalar(select(SpineVersion).where(SpineVersion.id == proposal.version_id))
    try:
        if version is None:
            raise NotFoundError("not found")
        if proposal.action == ADD_ROW:
            authoring.add_row(db, principal, spine, version, headers=proposal.payload["after"])
        elif proposal.action == UPDATE_ROW:
            if proposal.row_id is None or proposal.expected_revision is None:
                raise ConflictError("proposal is missing its row reference")
            authoring.update_row(
                db,
                principal,
                spine,
                version,
                proposal.row_id,
                expected_revision=proposal.expected_revision,
                changes=proposal.payload["after"],
            )
        elif proposal.action == DELETE_ROW:
            _delete_row(db, principal, spine, version, proposal)
        else:
            raise ConflictError("unknown proposal action")
    except (ConflictError, NotFoundError) as exc:
        db.rollback()
        return _mark(db, principal, proposal, STALE, str(exc))
    except SpineError as exc:
        db.rollback()
        return _mark(db, principal, proposal, FAILED, str(exc))

    proposal.status = EXECUTED
    proposal.executed_at = datetime.now(UTC)
    audit_decision(
        db, principal, action="approval.executed", proposal_id=proposal.id, detail=proposal.action
    )
    db.commit()
    return proposal


def _mark(
    db: Session, principal: Principal, proposal: McpProposal, status: str, reason: str
) -> McpProposal:
    set_tenant_context(db, principal.tenant.id)
    stored = db.get(McpProposal, proposal.id)
    if stored is None:
        raise McpNotFound("not found")
    stored.status = status
    stored.failure_reason = reason[:500]
    audit_decision(
        db, principal, action=f"approval.{status.lower()}", proposal_id=stored.id, detail=reason
    )
    db.commit()
    return stored


def _delete_row(
    db: Session,
    principal: Principal,
    spine: Spine,
    version: SpineVersion,
    proposal: McpProposal,
) -> None:
    authoring.require_writer(principal, spine)
    if version.status not in WRITABLE_STATUSES:
        raise ConflictError("version is not editable in its current status")
    if proposal.row_id is None or proposal.expected_revision is None:
        raise ConflictError("proposal is missing its row reference")
    row = db.scalar(
        select(SpineRow)
        .where(SpineRow.id == proposal.row_id, SpineRow.version_id == version.id)
        .with_for_update()
    )
    if row is None:
        raise NotFoundError("not found")
    if row.content_revision != proposal.expected_revision:
        raise ConflictError("row changed since it was proposed; a new proposal is required")
    db.delete(row)
    db.flush()
