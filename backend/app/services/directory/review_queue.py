"""Review queue: versions awaiting SME action. Read-only.

SME_REVIEWER sees versions assigned to them. ADMIN sees every queued version in the tenant.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import MembershipRole, Spine, SpineVersion, VersionStatus
from app.db.session import set_tenant_context
from app.services.identity import Principal

QUEUE_STATUSES: frozenset[VersionStatus] = frozenset(
    {VersionStatus.IN_REVIEW, VersionStatus.CHANGES_REQUESTED}
)


@dataclass(frozen=True)
class QueueItem:
    version_id: uuid.UUID
    spine_id: uuid.UUID
    spine_title: str
    version_number: int
    status: VersionStatus
    assigned_sme_id: uuid.UUID | None
    submitted_at: datetime | None


def list_review_queue(db: Session, principal: Principal) -> list[QueueItem]:
    role = principal.membership.role
    if role not in (MembershipRole.SME_REVIEWER, MembershipRole.ADMIN):
        raise PermissionError("review queue requires SME_REVIEWER or ADMIN")
    set_tenant_context(db, principal.tenant.id)
    stmt = (
        select(SpineVersion, Spine.title)
        .join(Spine, Spine.id == SpineVersion.spine_id)
        .where(
            SpineVersion.tenant_id == principal.tenant.id,
            SpineVersion.status.in_(QUEUE_STATUSES),
        )
        .order_by(SpineVersion.submitted_at.asc().nulls_last(), SpineVersion.id)
    )
    if role == MembershipRole.SME_REVIEWER:
        stmt = stmt.where(SpineVersion.assigned_sme_id == principal.user.id)
    return [
        QueueItem(
            version_id=version.id,
            spine_id=version.spine_id,
            spine_title=title,
            version_number=version.version_number,
            status=version.status,
            assigned_sme_id=version.assigned_sme_id,
            submitted_at=version.submitted_at,
        )
        for version, title in db.execute(stmt).all()
    ]
