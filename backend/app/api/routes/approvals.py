"""Human review of agent-write proposals. Human users only; deny by default.

An MCP client credential cannot reach these routes: it is rejected by the explicit
header check below and cannot be decoded as a user session token.
Approval and rejection require the exact proposal hash the reviewer was shown.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal, NoReturn

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from app.api.deps import DbSession, require_roles
from app.db.models import MembershipRole
from app.services.identity import Principal
from app.services.mcp import proposals
from app.services.mcp.errors import (
    McpConflict,
    McpForbidden,
    McpInvalid,
    McpNotFound,
    McpServiceError,
)
from app.services.mcp.models import McpProposal

router = APIRouter(prefix="/api/v1/approvals", tags=["approvals"])

WriterPrincipal = Annotated[
    Principal, Depends(require_roles(MembershipRole.CREATOR, MembershipRole.ADMIN))
]


def _reject_mcp_credentials(request: Request) -> None:
    """Agent credentials can never approve, reject or read approvals."""
    if request.headers.get("authorization", "").lower().startswith("bearer mcp_"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")


class DecisionRequest(BaseModel):
    proposal_hash: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    note: str = Field(default="", max_length=1000)


class ProposalOut(BaseModel):
    proposal_id: uuid.UUID
    tool: str
    action: str
    status: str
    spine_id: uuid.UUID
    version_id: uuid.UUID
    row_id: uuid.UUID | None
    expected_revision: int | None
    proposal_hash: str
    payload: dict[str, Any]
    created_at: datetime
    decided_at: datetime | None
    failure_reason: str


def _http(exc: McpServiceError) -> NoReturn:
    if isinstance(exc, McpNotFound):
        code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, McpForbidden):
        code = status.HTTP_403_FORBIDDEN
    elif isinstance(exc, McpConflict):
        code = status.HTTP_409_CONFLICT
    elif isinstance(exc, McpInvalid):
        code = status.HTTP_422_UNPROCESSABLE_ENTITY
    else:
        code = status.HTTP_400_BAD_REQUEST
    raise HTTPException(status_code=code, detail=str(exc)) from exc


def _out(proposal: McpProposal) -> ProposalOut:
    return ProposalOut(
        proposal_id=proposal.id,
        tool=proposal.tool,
        action=proposal.action,
        status=proposal.status,
        spine_id=proposal.spine_id,
        version_id=proposal.version_id,
        row_id=proposal.row_id,
        expected_revision=proposal.expected_revision,
        proposal_hash=proposal.proposal_hash,
        payload=proposal.payload,
        created_at=proposal.created_at,
        decided_at=proposal.decided_at,
        failure_reason=proposal.failure_reason,
    )


@router.get(
    "",
    response_model=list[ProposalOut],
    dependencies=[Depends(_reject_mcp_credentials)],
)
def list_proposals(
    principal: WriterPrincipal,
    db: DbSession,
    status_filter: Annotated[
        Literal["PENDING", "APPROVED", "EXECUTED", "REJECTED", "STALE", "FAILED"] | None,
        Query(alias="status"),
    ] = None,
) -> list[ProposalOut]:
    rows = proposals.list_proposals(db, principal, status_filter)
    return [_out(row) for row in rows]


@router.post(
    "/{proposal_id}/approve",
    response_model=ProposalOut,
    dependencies=[Depends(_reject_mcp_credentials)],
)
def approve(
    proposal_id: uuid.UUID, body: DecisionRequest, principal: WriterPrincipal, db: DbSession
) -> ProposalOut:
    try:
        proposal = proposals.approve(
            db,
            principal,
            proposal_id=proposal_id,
            proposal_hash=body.proposal_hash,
            note=body.note,
        )
    except McpServiceError as exc:
        _http(exc)
    return _out(proposal)


@router.post(
    "/{proposal_id}/reject",
    response_model=ProposalOut,
    dependencies=[Depends(_reject_mcp_credentials)],
)
def reject(
    proposal_id: uuid.UUID, body: DecisionRequest, principal: WriterPrincipal, db: DbSession
) -> ProposalOut:
    try:
        proposal = proposals.reject(
            db,
            principal,
            proposal_id=proposal_id,
            proposal_hash=body.proposal_hash,
            note=body.note,
        )
    except McpServiceError as exc:
        _http(exc)
    return _out(proposal)
