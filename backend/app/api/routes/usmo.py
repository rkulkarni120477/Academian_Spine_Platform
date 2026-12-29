"""USMO registry routes. Reads need any authenticated member; imports need ADMIN."""

from __future__ import annotations

from typing import Annotated, NoReturn

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import DbSession, Principal_, require_roles
from app.db.models import MembershipRole
from app.services.usmo import registry
from app.services.usmo.models import UsmoEntry

router = APIRouter(tags=["usmo"])
AdminPrincipal = Annotated[object, Depends(require_roles(MembershipRole.ADMIN))]


class ImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: str = Field(pattern="^(csv|jsonl)$")
    content: str = Field(min_length=1, max_length=1_048_576)


class UsmoEntryOut(BaseModel):
    usmo_id: str
    title: str
    description: str


def _out(entry: UsmoEntry) -> UsmoEntryOut:
    return UsmoEntryOut(usmo_id=entry.usmo_id, title=entry.title, description=entry.description)


def _fail(exc: Exception) -> NoReturn:
    raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get("/api/v1/usmo/entries", response_model=list[UsmoEntryOut])
def list_entries(principal: Principal_, db: DbSession) -> list[UsmoEntryOut]:
    return [_out(e) for e in registry.list_usmo_entries(db, principal.tenant.id)]


@router.post(
    "/api/v1/usmo/entries/import",
    status_code=status.HTTP_201_CREATED,
    response_model=list[UsmoEntryOut],
)
def import_entries(
    body: ImportRequest, principal: Principal_, db: DbSession, _admin: AdminPrincipal
) -> list[UsmoEntryOut]:
    try:
        entries = registry.import_usmo_entries(
            db, principal.tenant.id, principal.user.id, body.format, body.content
        )
    except registry.UsmoError as exc:
        _fail(exc)
    db.commit()
    return [_out(e) for e in entries]
