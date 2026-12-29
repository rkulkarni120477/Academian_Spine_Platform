"""SME review and publication. Every decision here is a named human action.

There is no code path in this module that an agent can reach to approve or publish.

Transitions:
    DRAFT | GENERATED | CHANGES_REQUESTED --submit--> IN_REVIEW
    IN_REVIEW --request changes (assigned SME)--> CHANGES_REQUESTED
    IN_REVIEW --approve (assigned SME)--> APPROVED
    APPROVED --publish (ADMIN or owning CREATOR)--> PUBLISHED
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    AuditEvent,
    MembershipRole,
    Spine,
    SpineRow,
    SpineVersion,
    TenantMembership,
    User,
    VersionStatus,
)
from app.db.session import set_tenant_context
from app.services.identity import Principal
from app.services.spine.authoring import (
    ConflictError,
    ForbiddenError,
    InvalidInputError,
    require_writer,
)
from app.services.spine.contract import FIELD_TO_HEADER, mechanical_check

SUBMITTABLE: frozenset[VersionStatus] = frozenset(
    {VersionStatus.DRAFT, VersionStatus.GENERATED, VersionStatus.CHANGES_REQUESTED}
)
MAX_COMMENT_CHARS = 2000


def _audit(
    db: Session,
    principal: Principal,
    *,
    action: str,
    version: SpineVersion,
    detail: str = "",
) -> None:
    db.add(
        AuditEvent(
            id=uuid.uuid4(),
            tenant_id=principal.tenant.id,
            actor_user_id=principal.user.id,
            action=action,
            entity_type="spine_version",
            entity_id=version.id,
            detail=detail,
        )
    )


def _ensure_context(db: Session, principal: Principal) -> None:
    set_tenant_context(db, principal.tenant.id)


def _require_assigned_sme(principal: Principal, version: SpineVersion) -> None:
    if principal.membership.role != MembershipRole.SME_REVIEWER:
        raise ForbiddenError("forbidden")
    if version.assigned_sme_id != principal.user.id:
        raise ForbiddenError("forbidden")


def _row_dicts(db: Session, version: SpineVersion) -> list[dict[str, str]]:
    rows = db.scalars(
        select(SpineRow).where(SpineRow.version_id == version.id).order_by(SpineRow.position)
    ).all()
    return [{name: getattr(row, name) for name in FIELD_TO_HEADER} for row in rows]


def assign_sme(
    db: Session,
    principal: Principal,
    spine: Spine,
    version: SpineVersion,
    sme_user_id: uuid.UUID,
) -> SpineVersion:
    require_writer(principal, spine)
    _ensure_context(db, principal)
    if version.status in (VersionStatus.APPROVED, VersionStatus.PUBLISHED):
        raise ConflictError("an approved or published version cannot be reassigned")

    membership = db.scalar(
        select(TenantMembership).where(
            TenantMembership.tenant_id == principal.tenant.id,
            TenantMembership.user_id == sme_user_id,
            TenantMembership.role == MembershipRole.SME_REVIEWER,
            TenantMembership.is_active.is_(True),
        )
    )
    if membership is None:
        raise InvalidInputError("the assignee must be an active SME reviewer in this tenant")

    version.assigned_sme_id = sme_user_id
    _audit(db, principal, action="assign_sme", version=version, detail=str(sme_user_id))
    db.commit()
    return version


def submit_for_review(
    db: Session, principal: Principal, spine: Spine, version: SpineVersion
) -> SpineVersion:
    require_writer(principal, spine)
    _ensure_context(db, principal)
    if version.status not in SUBMITTABLE:
        raise ConflictError("version cannot be submitted from its current status")
    if version.assigned_sme_id is None:
        raise ConflictError("assign an SME reviewer before submitting")

    report = mechanical_check(_row_dicts(db, version))
    if report.row_count == 0:
        raise ConflictError("a version with no rows cannot be submitted")
    if not report.passed:
        raise ConflictError("mechanical validation must pass before submission")

    version.status = VersionStatus.IN_REVIEW
    version.submitted_at = datetime.now(UTC)
    _audit(db, principal, action="submit_for_review", version=version)
    db.commit()
    return version


def request_changes(
    db: Session,
    principal: Principal,
    version: SpineVersion,
    comment: str,
) -> SpineVersion:
    _ensure_context(db, principal)
    _require_assigned_sme(principal, version)
    if version.status != VersionStatus.IN_REVIEW:
        raise ConflictError("changes can be requested only while in review")
    clean = comment.strip()
    if not clean or len(clean) > MAX_COMMENT_CHARS:
        raise InvalidInputError(f"comment must be 1 to {MAX_COMMENT_CHARS} characters")

    version.status = VersionStatus.CHANGES_REQUESTED
    _audit(db, principal, action="request_changes", version=version, detail=clean)
    db.commit()
    return version


def approve(db: Session, principal: Principal, version: SpineVersion) -> SpineVersion:
    _ensure_context(db, principal)
    _require_assigned_sme(principal, version)
    if version.status != VersionStatus.IN_REVIEW:
        raise ConflictError("only a version in review can be approved")
    report = mechanical_check(_row_dicts(db, version))
    if not report.passed:
        raise ConflictError("mechanical validation must pass before approval")

    version.status = VersionStatus.APPROVED
    version.approved_by = principal.user.id
    version.approved_at = datetime.now(UTC)
    _audit(db, principal, action="approve", version=version)
    db.commit()
    return version


def publish(db: Session, principal: Principal, spine: Spine, version: SpineVersion) -> SpineVersion:
    require_writer(principal, spine)
    _ensure_context(db, principal)
    if version.status != VersionStatus.APPROVED or version.approved_by is None:
        raise ConflictError("only an approved version with an approval record can be published")

    # Publishing supersedes any earlier published version of the same Spine.
    prior = db.scalars(
        select(SpineVersion).where(
            SpineVersion.spine_id == spine.id,
            SpineVersion.status == VersionStatus.PUBLISHED,
        )
    ).all()
    for old in prior:
        old.status = VersionStatus.APPROVED  # kept as an approved record, no longer current
        _audit(db, principal, action="superseded", version=old, detail=str(version.id))

    version.status = VersionStatus.PUBLISHED
    version.published_by = principal.user.id
    version.published_at = datetime.now(UTC)
    _audit(db, principal, action="publish", version=version)
    db.commit()
    return version


def list_audit(db: Session, principal: Principal, version: SpineVersion) -> list[dict[str, str]]:
    _ensure_context(db, principal)
    if principal.membership.role not in (MembershipRole.ADMIN, MembershipRole.CREATOR):
        raise ForbiddenError("forbidden")
    events = db.scalars(
        select(AuditEvent).where(AuditEvent.entity_id == version.id).order_by(AuditEvent.created_at)
    ).all()
    actors = (
        {
            u.id: u.email
            for u in db.scalars(
                select(User).where(User.id.in_([e.actor_user_id for e in events]))
            ).all()
        }
        if events
        else {}
    )
    return [
        {
            "action": e.action,
            "actor": actors.get(e.actor_user_id, "unknown"),
            "detail": e.detail,
            "created_at": e.created_at.isoformat(),
        }
        for e in events
    ]


__all__ = [
    "approve",
    "assign_sme",
    "list_audit",
    "publish",
    "request_changes",
    "submit_for_review",
]
