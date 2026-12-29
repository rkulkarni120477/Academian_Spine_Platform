"""Standards crosswalk routes (P8). Disabled: every route answers 404 unless the flag is on.

Authentication is applied before the flag check, so the disabled surface does not reveal
its existence to unauthenticated callers. Mutating routes are ADMIN only.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import DbSession, Principal_, require_roles
from app.db.models import MembershipRole
from app.services.crosswalk import crosswalk_enabled

router = APIRouter(tags=["crosswalk"])
AdminPrincipal = Annotated[object, Depends(require_roles(MembershipRole.ADMIN))]


def _require_enabled() -> None:
    if not crosswalk_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not found")


@router.get("/api/v1/crosswalk/status")
def crosswalk_status(principal: Principal_, db: DbSession) -> dict[str, object]:
    """Always answers. Reports whether the feature is enabled; it reads no data."""
    return {"enabled": crosswalk_enabled()}


@router.get("/api/v1/crosswalk/candidates", dependencies=[Depends(_require_enabled)])
def list_candidates(principal: Principal_, db: DbSession) -> list[dict[str, object]]:
    # Enabled only after candidate data and acceptance criteria are approved.
    return []


@router.post("/api/v1/crosswalk/candidates/generate", dependencies=[Depends(_require_enabled)])
def generate_candidates(
    principal: Principal_, db: DbSession, _admin: AdminPrincipal
) -> dict[str, str]:
    # No agent path is wired in this phase.
    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="not implemented")
