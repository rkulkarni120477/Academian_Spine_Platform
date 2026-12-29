"""Tenant user directory and review queue. Every route uses ``require_roles`` (deny by default).

The directory serves the SME picker. The review queue lists versions awaiting SME action.
Neither route approves, publishes, or mints identifiers.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from app.api.deps import DbSession, require_roles
from app.db.models import MembershipRole, VersionStatus
from app.services.directory import review_queue, users
from app.services.identity import Principal

router = APIRouter(tags=["directory"])

DirectoryPrincipal = Annotated[
    Principal, Depends(require_roles(MembershipRole.CREATOR, MembershipRole.ADMIN))
]
ReviewerPrincipal = Annotated[
    Principal,
    Depends(require_roles(MembershipRole.SME_REVIEWER, MembershipRole.ADMIN)),
]


class DirectoryUserOut(BaseModel):
    id: uuid.UUID
    name: str
    email: str
    role: str
    is_active: bool


class QueueItemOut(BaseModel):
    version_id: uuid.UUID
    spine_id: uuid.UUID
    spine_title: str
    version_number: int
    status: str
    assigned_sme_id: uuid.UUID | None
    submitted_at: str | None


@router.get("/api/v1/directory/users", response_model=list[DirectoryUserOut])
def list_users(
    principal: DirectoryPrincipal,
    db: DbSession,
    role: Annotated[MembershipRole | None, Query()] = None,
    include_inactive: Annotated[bool, Query()] = False,
) -> list[DirectoryUserOut]:
    try:
        found = users.list_directory_users(
            db, principal, role=role, include_inactive=include_inactive
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden") from exc
    return [
        DirectoryUserOut(
            id=u.id,
            name=u.name,
            email=u.email,
            role=str(u.role),
            is_active=u.is_active,
        )
        for u in found
    ]


@router.get("/api/v1/reviews/queue", response_model=list[QueueItemOut])
def list_queue(principal: ReviewerPrincipal, db: DbSession) -> list[QueueItemOut]:
    try:
        items = review_queue.list_review_queue(db, principal)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden") from exc
    return [
        QueueItemOut(
            version_id=i.version_id,
            spine_id=i.spine_id,
            spine_title=i.spine_title,
            version_number=i.version_number,
            status=str(VersionStatus(i.status)),
            assigned_sme_id=i.assigned_sme_id,
            submitted_at=i.submitted_at.isoformat() if i.submitted_at else None,
        )
        for i in items
    ]
