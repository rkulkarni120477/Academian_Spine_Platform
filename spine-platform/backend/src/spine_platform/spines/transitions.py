"""Spine lifecycle transitions (Phase E state changes).

Mirrors the reference app/services/spine/review.py rules. The database enforces the status
graph (migration 0007); this module enforces who may act and the preconditions.

    DRAFT | GENERATED | CHANGES_REQUESTED --submit (writer)--> IN_REVIEW
    IN_REVIEW --request changes (assigned SME)--> CHANGES_REQUESTED
    IN_REVIEW --approve (assigned SME, human role)--> APPROVED
    APPROVED --publish (ADMIN or owning CREATOR, human role)--> PUBLISHED

Only approve and publish run on the human-approver engine. No agent path reaches them.
Each status UPDATE is conditional on the status it expects, so a concurrent change fails
instead of overwriting it.
"""

from __future__ import annotations

import json
import uuid

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.export.national import NATIONAL_FIELDS
from spine_platform.spines.core import CoreActor, CoreError
from spine_platform.spines.validation import mechanical_check

SUBMITTABLE = ("DRAFT", "GENERATED", "CHANGES_REQUESTED")
MAX_COMMENT_CHARS = 2000


def _forbidden() -> CoreError:
    return CoreError(403, "FORBIDDEN", "forbidden")


def _conflict(message: str) -> CoreError:
    return CoreError(409, "CONFLICT", message)


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def _load(session, spine_id: uuid.UUID, version_id: uuid.UUID) -> tuple[dict, dict]:
    spine = (
        session.execute(
            sa.text(
                "SELECT id, created_by, assigned_sme_id, status, current_version_id FROM spines "
                "WHERE id = :id"
            ),
            {"id": spine_id},
        )
        .mappings()
        .one_or_none()
    )
    version = (
        session.execute(
            sa.text(
                "SELECT id, spine_id, status, content_revision FROM spine_versions "
                "WHERE id = :id AND spine_id = :spine"
            ),
            {"id": version_id, "spine": spine_id},
        )
        .mappings()
        .one_or_none()
    )
    if spine is None or version is None:
        raise CoreError(404, "NOT_FOUND", "not found")
    return dict(spine), dict(version)


def _require_writer_for(actor: CoreActor, spine: dict) -> None:
    if "ADMIN" in actor.roles:
        return
    if "CREATOR" in actor.roles and spine["created_by"] == actor.user_id:
        return
    raise _forbidden()


def _require_assigned_sme(actor: CoreActor, spine: dict) -> None:
    if "SME_REVIEWER" not in actor.roles or spine["assigned_sme_id"] != actor.user_id:
        raise _forbidden()


def _rows(session, version_id: uuid.UUID) -> list[dict]:
    columns = ", ".join(NATIONAL_FIELDS)
    return [
        dict(row)
        for row in session.execute(
            sa.text(
                f"SELECT {columns} FROM spine_rows WHERE spine_version_id = :version "
                "ORDER BY row_order"
            ),
            {"version": version_id},
        ).mappings()
    ]


def _audit(session, actor: CoreActor, spine_id, version_id, action: str, detail: str = "") -> None:
    session.execute(
        sa.text(
            "INSERT INTO audit_events (id, tenant_id, actor_id, action, entity_type, entity_id, "
            "spine_id, version_id, details) VALUES (:id, :tenant, :actor, :action, "
            "'spine_version', :entity, :spine, :version, CAST(:details AS jsonb))"
        ),
        {
            "id": uuid.uuid4(),
            "tenant": actor.tenant_id,
            "actor": actor.user_id,
            "action": action,
            "entity": str(version_id),
            "spine": spine_id,
            "version": version_id,
            "details": json.dumps({"detail": detail}),
        },
    )


def assign_sme(
    engine: Engine,
    actor: CoreActor,
    spine_id: uuid.UUID,
    version_id: uuid.UUID,
    sme_user_id: uuid.UUID,
) -> dict:
    if not actor.roles.intersection({"CREATOR", "ADMIN"}):
        raise _forbidden()
    with _session(engine, actor) as session, session.begin():
        spine, version = _load(session, spine_id, version_id)
        _require_writer_for(actor, spine)
        if version["status"] in ("APPROVED", "PUBLISHED"):
            raise _conflict("an approved or published version cannot be reassigned")
        member = session.execute(
            sa.text(
                "SELECT 1 FROM tenant_memberships WHERE user_id = :user AND role = 'SME_REVIEWER' "
                "AND is_active"
            ),
            {"user": sme_user_id},
        ).first()
        if member is None:
            raise CoreError(422, "INVALID_INPUT", "the assignee must be an active SME reviewer")
        session.execute(
            sa.text("UPDATE spines SET assigned_sme_id = :sme WHERE id = :id"),
            {"sme": sme_user_id, "id": spine_id},
        )
        _audit(session, actor, spine_id, version_id, "assign_sme", str(sme_user_id))
    return {"id": version_id, "status": version["status"], "assigned_sme_id": sme_user_id}


def submit_for_review(
    engine: Engine, actor: CoreActor, spine_id: uuid.UUID, version_id: uuid.UUID
) -> dict:
    if not actor.roles.intersection({"CREATOR", "ADMIN"}):
        raise _forbidden()
    with _session(engine, actor) as session, session.begin():
        spine, version = _load(session, spine_id, version_id)
        _require_writer_for(actor, spine)
        if version["status"] not in SUBMITTABLE:
            raise _conflict("version cannot be submitted from its current status")
        if spine["assigned_sme_id"] is None:
            raise _conflict("assign an SME reviewer before submitting")
        rows = _rows(session, version_id)
        report = mechanical_check(rows)
        if report.row_count == 0:
            raise _conflict("a version with no rows cannot be submitted")
        if not report.passed:
            raise _conflict("mechanical validation must pass before submission")
        _set_status(session, spine_id, version_id, version["status"], "IN_REVIEW")
        _ensure_sme_review(session, actor, spine_id, version_id, spine["assigned_sme_id"])
        _audit(session, actor, spine_id, version_id, "submit_for_review")
    return {"id": version_id, "status": "IN_REVIEW"}


def _ensure_sme_review(session, actor: CoreActor, spine_id, version_id, sme_id) -> None:
    """Reference rule: submit creates one PENDING SME review. Resubmit after changes reuses it."""
    pending = session.execute(
        sa.text(
            "SELECT 1 FROM reviews WHERE version_id = :v AND review_type = 'SME' "
            "AND status = 'PENDING' FOR UPDATE"
        ),
        {"v": version_id},
    ).first()
    if pending is not None:
        return
    session.execute(
        sa.text(
            "INSERT INTO reviews (id, tenant_id, spine_id, version_id, reviewer_id, status, "
            "review_type, submitted_at) VALUES (:id, :tenant, :spine, :version, :reviewer, "
            "CAST('PENDING' AS review_status), CAST('SME' AS review_type), now())"
        ),
        {
            "id": uuid.uuid4(),
            "tenant": actor.tenant_id,
            "spine": spine_id,
            "version": version_id,
            "reviewer": sme_id,
        },
    )


def request_changes(
    engine: Engine,
    actor: CoreActor,
    spine_id: uuid.UUID,
    version_id: uuid.UUID,
    comment: str,
) -> dict:
    clean = comment.strip()
    if not clean or len(clean) > MAX_COMMENT_CHARS:
        raise CoreError(
            422, "INVALID_INPUT", f"comment must be 1 to {MAX_COMMENT_CHARS} characters"
        )
    with _session(engine, actor) as session, session.begin():
        spine, version = _load(session, spine_id, version_id)
        _require_assigned_sme(actor, spine)
        if version["status"] != "IN_REVIEW":
            raise _conflict("changes can be requested only while in review")
        _set_status(session, spine_id, version_id, "IN_REVIEW", "CHANGES_REQUESTED")
        _audit(session, actor, spine_id, version_id, "request_changes", clean)
    return {"id": version_id, "status": "CHANGES_REQUESTED"}


def approve(
    human_engine: Engine, actor: CoreActor, spine_id: uuid.UUID, version_id: uuid.UUID, notes: str
) -> dict:
    with _session(human_engine, actor) as session, session.begin():
        spine, version = _load(session, spine_id, version_id)
        _require_assigned_sme(actor, spine)
        if version["status"] != "IN_REVIEW":
            raise _conflict("only a version in review can be approved")
        if not mechanical_check(_rows(session, version_id)).passed:
            raise _conflict("mechanical validation must pass before approval")
        _set_status(session, spine_id, version_id, "IN_REVIEW", "APPROVED", approved=True)
        session.execute(
            sa.text(
                "INSERT INTO approvals (id, tenant_id, spine_id, version_id, approved_by, "
                "decision, notes) VALUES (:id, :tenant, :spine, :version, :user, 'APPROVED', "
                ":notes)"
            ),
            {
                "id": uuid.uuid4(),
                "tenant": actor.tenant_id,
                "spine": spine_id,
                "version": version_id,
                "user": actor.user_id,
                "notes": notes[:2000] or None,
            },
        )
        _audit(session, actor, spine_id, version_id, "approve")
    return {"id": version_id, "status": "APPROVED"}


def publish(
    human_engine: Engine, actor: CoreActor, spine_id: uuid.UUID, version_id: uuid.UUID
) -> dict:
    with _session(human_engine, actor) as session, session.begin():
        spine, version = _load(session, spine_id, version_id)
        _require_writer_for(actor, spine)
        if version["status"] != "APPROVED":
            raise _conflict("only an approved version can be published")
        superseded = session.execute(
            sa.text(
                "UPDATE spine_versions SET status = 'APPROVED' WHERE spine_id = :spine "
                "AND status = 'PUBLISHED' AND id <> :version RETURNING id"
            ),
            {"spine": spine_id, "version": version_id},
        ).all()
        for (old_id,) in superseded:
            _audit(session, actor, spine_id, old_id, "superseded", str(version_id))
        session.execute(
            sa.text("UPDATE spines SET current_version_id = :version WHERE id = :id"),
            {"version": version_id, "id": spine_id},
        )
        _set_status(session, spine_id, version_id, "APPROVED", "PUBLISHED", published=True)
        session.execute(
            sa.text(
                "INSERT INTO publication_records (id, tenant_id, spine_id, version_id, "
                "published_by) "
                "VALUES (:id, :tenant, :spine, :version, :user)"
            ),
            {
                "id": uuid.uuid4(),
                "tenant": actor.tenant_id,
                "spine": spine_id,
                "version": version_id,
                "user": actor.user_id,
            },
        )
        _audit(session, actor, spine_id, version_id, "publish")
    return {"id": version_id, "status": "PUBLISHED"}


def _set_status(
    session,
    spine_id: uuid.UUID,
    version_id: uuid.UUID,
    expected: str,
    new: str,
    *,
    approved: bool = False,
    published: bool = False,
) -> None:
    """Conditional status change; a concurrent change fails instead of being overwritten."""
    extra = ""
    if approved:
        extra = ", approved_at = now()"
    if published:
        extra = ", published_at = now()"
    updated = session.execute(
        sa.text(
            f"UPDATE spine_versions SET status = CAST(:new AS spine_status){extra} "
            "WHERE id = :version AND status = CAST(:expected AS spine_status) RETURNING id"
        ),
        {"new": new, "expected": expected, "version": version_id},
    ).first()
    if updated is None:
        raise _conflict("version changed; reload and try again")
    session.execute(
        sa.text(
            "UPDATE spines SET status = CAST(:new AS spine_status) "
            "WHERE id = :spine AND current_version_id = :version"
        ),
        {"new": new, "spine": spine_id, "version": version_id},
    )
