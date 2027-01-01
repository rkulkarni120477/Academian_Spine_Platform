"""Review queue and tenant user directory (Phase E, read-only).

Rules follow the reference app/services/directory/review_queue.py and users.py:
- Queue: SME_REVIEWER sees versions assigned to them. ADMIN sees all. Other roles are refused.
  Queue statuses are IN_REVIEW and CHANGES_REQUESTED.
- Directory: CREATOR and ADMIN may list. Inactive users are listed only for ADMIN, on request.
  Password hashes and other credentials are never selected.

Known difference, recorded in DECISIONS-LOG.md: the target has no submitted_at column. The
submission time is taken from the latest submit_for_review audit event.
"""

from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.spines.core import CoreActor, CoreError

QUEUE_STATUSES = ("IN_REVIEW", "CHANGES_REQUESTED")
DIRECTORY_ROLES = frozenset({"CREATOR", "ADMIN"})
DIRECTORY_ROLE_NAMES = frozenset({"CREATOR", "SME_REVIEWER", "ADMIN", "VIEWER"})


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def list_review_queue(engine: Engine, actor: CoreActor) -> list[dict[str, Any]]:
    if not actor.roles.intersection({"SME_REVIEWER", "ADMIN"}):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    scope_clause = " AND sp.assigned_sme_id = :user" if "SME_REVIEWER" in actor.roles else ""
    with _session(engine, actor) as session, session.begin():
        rows = (
            session.execute(
                sa.text(
                    "SELECT v.id AS version_id, v.spine_id, sp.name AS spine_title, "
                    "v.version_number, v.status::text AS status, sp.assigned_sme_id, "
                    "(SELECT MAX(a.created_at) FROM audit_events a "
                    " WHERE a.version_id = v.id AND a.action = 'submit_for_review') "
                    "  AS submitted_at "
                    "FROM spine_versions v JOIN spines sp ON sp.id = v.spine_id "
                    "WHERE v.status::text IN ('IN_REVIEW', 'CHANGES_REQUESTED')"
                    + scope_clause
                    + " ORDER BY submitted_at ASC NULLS LAST, v.id"
                ),
                {"user": actor.user_id},
            )
            .mappings()
            .all()
        )
    return [
        {
            **dict(row),
            "submitted_at": row["submitted_at"].isoformat() if row["submitted_at"] else None,
        }
        for row in rows
    ]


def list_directory_users(
    engine: Engine,
    actor: CoreActor,
    role: str | None = None,
    include_inactive: bool = False,
) -> list[dict[str, Any]]:
    if not actor.roles.intersection(DIRECTORY_ROLES):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    if include_inactive and "ADMIN" not in actor.roles:
        raise CoreError(403, "FORBIDDEN", "include_inactive requires ADMIN")
    if role is not None and role not in DIRECTORY_ROLE_NAMES:
        raise CoreError(422, "INVALID_INPUT", "unknown role")
    clauses = ["m.tenant_id = :tenant"]
    if not include_inactive:
        clauses.append("m.is_active AND u.is_active")
    if role is not None:
        clauses.append("m.role::text = :role")
    where = " AND ".join(clauses)
    with _session(engine, actor) as session, session.begin():
        rows = (
            session.execute(
                sa.text(
                    "SELECT u.id, u.name, u.email, m.role::text AS role, "
                    "(m.is_active AND u.is_active) AS is_active "
                    "FROM users u JOIN tenant_memberships m ON m.user_id = u.id "
                    f"WHERE {where} ORDER BY u.name, u.email"
                ),
                {"tenant": actor.tenant_id, "role": role},
            )
            .mappings()
            .all()
        )
    return [dict(row) for row in rows]


ACTIVE_SME_REVIEW_STATUSES = ("PENDING", "IN_PROGRESS")


def list_assigned_reviews(engine: Engine, actor: CoreActor) -> dict[str, Any]:
    """Reference GET /reviews/assigned: the SME's active SME reviews, oldest first.

    Returns the reference ReviewListResponse envelope. Only SME_REVIEWER may call it.
    """
    if "SME_REVIEWER" not in actor.roles:
        raise CoreError(403, "FORBIDDEN", "Only SME_REVIEWER may list assigned reviews")
    with _session(engine, actor) as session, session.begin():
        rows = (
            session.execute(
                sa.text(
                    "SELECT r.id, r.spine_id, r.version_id, r.reviewer_id, "
                    "  u.name AS reviewer_name, r.status::text AS status, "
                    "  r.review_type::text AS review_type, r.comments, r.submitted_at, "
                    "  r.completed_at, r.created_at, r.updated_at, "
                    "  v.status::text AS version_status, v.content_revision, "
                    "  sp.review_due_date "
                    "FROM reviews r "
                    "JOIN spine_versions v ON v.id = r.version_id "
                    "JOIN spines sp ON sp.id = r.spine_id "
                    "LEFT JOIN users u ON u.id = r.reviewer_id "
                    "WHERE r.reviewer_id = :user AND r.review_type = 'SME' "
                    "  AND r.status::text IN :statuses "
                    "ORDER BY r.created_at ASC, r.id ASC"
                ).bindparams(sa.bindparam("statuses", expanding=True)),
                {"user": actor.user_id, "statuses": list(ACTIVE_SME_REVIEW_STATUSES)},
            )
            .mappings()
            .all()
        )
    return {"items": [dict(row) for row in rows]}
