"""Latest version status per spine, for list views. Read-only.

Readers who may see only published versions (VIEWER) get the status of the latest
published version, so drafts are never revealed to them.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import MembershipRole, SpineVersion, VersionStatus
from app.db.session import set_tenant_context
from app.services.identity import Principal

PUBLISHED_ONLY_ROLES: frozenset[MembershipRole] = frozenset({MembershipRole.VIEWER})


def latest_statuses(
    db: Session, principal: Principal, spine_ids: list[uuid.UUID]
) -> dict[uuid.UUID, VersionStatus]:
    if not spine_ids:
        return {}
    set_tenant_context(db, principal.tenant.id)
    stmt = select(SpineVersion.spine_id, SpineVersion.version_number, SpineVersion.status).where(
        SpineVersion.spine_id.in_(spine_ids)
    )
    if principal.membership.role in PUBLISHED_ONLY_ROLES:
        stmt = stmt.where(SpineVersion.status == VersionStatus.PUBLISHED)
    latest: dict[uuid.UUID, tuple[int, VersionStatus]] = {}
    for spine_id, number, status in db.execute(stmt).all():
        current = latest.get(spine_id)
        if current is None or number > current[0]:
            latest[spine_id] = (number, status)
    return {spine_id: status for spine_id, (_, status) in latest.items()}
