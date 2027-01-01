"""Role-scoped spine list for the Spines page. Port of the reference GET /api/v1/spines.

Visibility (reference SpineService._role_visibility_filters):
- CREATOR: spines they created.
- ADMIN: every spine in the tenant.
- SME_REVIEWER: spines assigned to them or reviewed by them, excluding DRAFT.
- VIEWER: published spines only.

Each item carries the reference's list fields: user names, enrichment state, and the latest
unpack session. Unpack state comes from tenant_unpack_sessions (where MCP cursors are stored).
"""

from __future__ import annotations

import json
import math
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.spines.core import CoreActor, CoreError, _require_reader

SPINE_STATUSES = frozenset(
    {
        "DRAFT",
        "GENERATING",
        "GENERATED",
        "IN_REVIEW",
        "CHANGES_REQUESTED",
        "APPROVED",
        "PUBLISHED",
    }
)
# Enrichment batches still running (reference OPEN_STATUSES).
OPEN_ENRICHMENT_STATUSES = ("pending", "processing")
# Same batch size as the unpack cursor (reference BATCH_SIZE).
UNPACK_BATCH_SIZE = 200
MAX_LIMIT = 100


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def _visibility(actor: CoreActor) -> tuple[str, dict[str, Any]]:
    if "CREATOR" in actor.roles:
        return " AND s.created_by = :actor", {"actor": actor.user_id}
    if "ADMIN" in actor.roles:
        return "", {}
    if "SME_REVIEWER" in actor.roles:
        return (
            " AND (s.assigned_sme_id = :actor OR EXISTS (SELECT 1 FROM reviews r "
            "WHERE r.spine_id = s.id AND r.reviewer_id = :actor)) AND s.status <> 'DRAFT'",
            {"actor": actor.user_id},
        )
    if "VIEWER" in actor.roles:
        return " AND s.status = 'PUBLISHED'", {}
    raise CoreError(403, "FORBIDDEN", "Not allowed to list Spines")


def _unpack_fields(record: dict[str, Any] | None) -> dict[str, Any]:
    if record is None:
        return {
            "unpack_status": None,
            "unpack_committed_batches": None,
            "unpack_total_batches": None,
            "unpack_subject": None,
        }
    total_rows = len(record["source_row_ids"] or [])
    total = math.ceil(total_rows / UNPACK_BATCH_SIZE) if total_rows else 0
    if record["status"] == "completed":
        committed = total
    else:
        committed = min(record["next_index"] // UNPACK_BATCH_SIZE, total)
    return {
        "unpack_status": record["status"],
        "unpack_committed_batches": committed,
        "unpack_total_batches": total,
        "unpack_subject": record["subject"],
    }


def list_spines_page(
    engine: Engine,
    actor: CoreActor,
    *,
    limit: int = 20,
    offset: int = 0,
    status: str | None = None,
    q: str | None = None,
    cluster: str | None = None,
    pathway: str | None = None,
    sort: str = "newest",
) -> dict[str, Any]:
    _require_reader(actor)
    limit = max(1, min(limit, MAX_LIMIT))
    offset = max(0, offset)
    if sort not in ("newest", "oldest"):
        raise CoreError(422, "VALIDATION_FAILED", "sort must be newest or oldest")
    clauses, params = _visibility(actor)
    if status is not None:
        if status not in SPINE_STATUSES:
            raise CoreError(422, "VALIDATION_FAILED", "Invalid spine status filter")
        clauses += " AND s.status = :status"
        params["status"] = status
    needle = q.strip() if q else ""
    if needle:
        escaped = needle.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        clauses += " AND s.name ILIKE :q"
        params["q"] = f"%{escaped}%"
    if cluster and cluster.strip():
        clauses += " AND s.cluster = :cluster"
        params["cluster"] = cluster.strip()
    if pathway and pathway.strip():
        clauses += " AND s.pathway = :pathway"
        params["pathway"] = pathway.strip()
    order = "ASC" if sort == "oldest" else "DESC"

    with _session(engine, actor) as session, session.begin():
        total = session.execute(
            sa.text(f"SELECT count(*) FROM spines s WHERE TRUE{clauses}"), params
        ).scalar_one()
        rows = (
            session.execute(
                sa.text(
                    "SELECT s.id, s.name, s.cluster, s.cluster_code, s.pathway, s.pathway_code, "
                    "s.status::text AS status, s.current_version_id, s.created_by, "
                    "s.assigned_sme_id, s.review_due_date, s.created_at, s.updated_at "
                    f"FROM spines s WHERE TRUE{clauses} "
                    f"ORDER BY s.updated_at {order} LIMIT :limit OFFSET :offset"
                ),
                {**params, "limit": limit, "offset": offset},
            )
            .mappings()
            .all()
        )
        ids = [row["id"] for row in rows]
        user_ids = {row["created_by"] for row in rows} | {
            row["assigned_sme_id"] for row in rows if row["assigned_sme_id"] is not None
        }
        names: dict[Any, str] = {}
        if user_ids:
            names = {
                row["id"]: row["name"]
                for row in session.execute(
                    sa.text("SELECT id, name FROM users WHERE id = ANY(:ids)"),
                    {"ids": list(user_ids)},
                ).mappings()
            }
        enrichment: dict[Any, str] = {}
        if ids:
            for spine_id, status in session.execute(
                sa.text(
                    "SELECT DISTINCT spine_id, status FROM spine_enrichment_batch "
                    "WHERE spine_id = ANY(:ids)"
                ),
                {"ids": ids},
            ):
                if status in OPEN_ENRICHMENT_STATUSES:
                    enrichment[spine_id] = "running"
                elif enrichment.get(spine_id) != "running":
                    enrichment[spine_id] = "completed"
        unpack: dict[Any, dict[str, Any]] = {}
        if ids:
            for record in (
                session.execute(
                    sa.text(
                        "SELECT DISTINCT ON (spine_id) spine_id, status, subject, source_row_ids, "
                        "next_index FROM tenant_unpack_sessions "
                        "WHERE spine_id = ANY(:ids) AND status IN ('open', 'completed') "
                        "ORDER BY spine_id, created_at DESC"
                    ),
                    {"ids": ids},
                )
                .mappings()
                .all()
            ):
                ids_value = record["source_row_ids"]
                unpack[record["spine_id"]] = {
                    **dict(record),
                    "source_row_ids": json.loads(ids_value)
                    if isinstance(ids_value, str)
                    else (ids_value or []),
                }

    items = []
    for row in rows:
        item = {
            "id": str(row["id"]),
            "name": row["name"],
            "cluster": row["cluster"],
            "cluster_code": row["cluster_code"],
            "pathway": row["pathway"],
            "pathway_code": row["pathway_code"],
            "status": row["status"],
            "current_version_id": (
                str(row["current_version_id"]) if row["current_version_id"] else None
            ),
            "created_by": str(row["created_by"]),
            "created_by_name": names.get(row["created_by"]),
            "assigned_sme_id": (str(row["assigned_sme_id"]) if row["assigned_sme_id"] else None),
            "assigned_sme_name": (
                names.get(row["assigned_sme_id"]) if row["assigned_sme_id"] else None
            ),
            "review_due_date": (
                row["review_due_date"].isoformat() if row["review_due_date"] else None
            ),
            "enrichment_status": enrichment.get(row["id"]),
            "created_at": row["created_at"].isoformat(),
            "updated_at": row["updated_at"].isoformat(),
            **_unpack_fields(unpack.get(row["id"])),
        }
        items.append(item)
    return {"items": items, "total": int(total)}
