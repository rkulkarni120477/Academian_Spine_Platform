"""Admin management of MCP client credentials. ADMIN only, per tenant. Deny by default.

The plaintext token appears only in the response to the issuing request.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal, NoReturn

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.api.deps import AppSettings, DbSession, require_roles
from app.db.models import MembershipRole
from app.services.identity import Principal
from app.services.mcp import tokens
from app.services.mcp.errors import (
    McpAuthError,
    McpConflict,
    McpForbidden,
    McpInvalid,
    McpNotFound,
    McpServiceError,
)
from app.services.mcp.models import McpClient

router = APIRouter(prefix="/api/v1/mcp/clients", tags=["mcp"])


def _reject_mcp_credentials(request: Request) -> None:
    """An MCP client credential can never manage credentials."""
    if request.headers.get("authorization", "").lower().startswith("bearer mcp_"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")


AdminPrincipal = Annotated[Principal, Depends(require_roles(MembershipRole.ADMIN))]


class IssueRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    scope: Literal["read", "write"]


class ClientOut(BaseModel):
    id: uuid.UUID
    name: str
    scope: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    last_used_at: datetime | None


class IssuedOut(ClientOut):
    token: str


def _http(exc: McpServiceError) -> NoReturn:
    if isinstance(exc, McpNotFound):
        code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, McpForbidden | McpAuthError):
        code = status.HTTP_403_FORBIDDEN
    elif isinstance(exc, McpConflict):
        code = status.HTTP_409_CONFLICT
    elif isinstance(exc, McpInvalid):
        code = status.HTTP_422_UNPROCESSABLE_ENTITY
    else:
        code = status.HTTP_400_BAD_REQUEST
    raise HTTPException(status_code=code, detail=str(exc)) from exc


def _out(client: McpClient) -> ClientOut:
    return ClientOut(
        id=client.id,
        name=client.name,
        scope=client.scope,
        created_at=client.created_at,
        expires_at=client.expires_at,
        revoked_at=client.revoked_at,
        last_used_at=client.last_used_at,
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=IssuedOut,
    dependencies=[Depends(_reject_mcp_credentials)],
)
def issue_client(
    body: IssueRequest, principal: AdminPrincipal, db: DbSession, settings: AppSettings
) -> IssuedOut:
    try:
        client, token = tokens.issue_client(
            db, principal=principal, settings=settings, name=body.name, scope=body.scope
        )
    except McpServiceError as exc:
        _http(exc)
    return IssuedOut(**_out(client).model_dump(), token=token)


@router.get(
    "",
    response_model=list[ClientOut],
    dependencies=[Depends(_reject_mcp_credentials)],
)
def list_clients(principal: AdminPrincipal, db: DbSession) -> list[ClientOut]:
    try:
        clients = tokens.list_clients(db, principal)
    except McpServiceError as exc:
        _http(exc)
    return [_out(client) for client in clients]


@router.post(
    "/{client_id}/revoke",
    response_model=ClientOut,
    dependencies=[Depends(_reject_mcp_credentials)],
)
def revoke_client(client_id: uuid.UUID, principal: AdminPrincipal, db: DbSession) -> ClientOut:
    try:
        client = tokens.revoke_client(db, principal, client_id)
    except McpServiceError as exc:
        _http(exc)
    return _out(client)
