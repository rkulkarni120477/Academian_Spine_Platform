"""Read-only spine views for the MCP server.

Every query runs in a tenant-scoped session (INV-1), and the role rules match the REST core:
viewers see only published versions. Output shapes follow the reference unpack tools where the
target schema has the same data; see docs/DECISIONS-LOG.md for the fields that differ.
"""

from __future__ import annotations

import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.export.national import NATIONAL_FIELDS
from spine_platform.k12.fields import public_k12
from spine_platform.spines.core import DRAFT_READER_ROLES, READER_ROLES, CoreActor, CoreError

# Same caps as the reference unpack tools (LOOKUP_CAP).
LOOKUP_CAP = 200


def _forbidden() -> CoreError:
    return CoreError(403, "FORBIDDEN", "forbidden")


def _not_found(message: str = "not found") -> CoreError:
    return CoreError(404, "NOT_FOUND", message)


def _require_reader(actor: CoreActor) -> None:
    if not actor.roles.intersection(READER_ROLES):
        raise _forbidden()


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def _published_clause(actor: CoreActor) -> str:
    if actor.roles.intersection(DRAFT_READER_ROLES):
        return ""
    return (
        " AND EXISTS (SELECT 1 FROM spine_versions v WHERE v.spine_id = s.id "
        "AND v.status = 'PUBLISHED')"
    )


def _readable_spine(session, actor: CoreActor, spine_id: uuid.UUID) -> dict[str, Any]:
    row = (
        session.execute(
            sa.text(
                "SELECT s.id, s.name, s.status, s.current_version_id FROM spines s "
                "WHERE s.id = :id" + _published_clause(actor)
            ),
            {"id": spine_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise _not_found()
    return dict(row)


def _current_version(session, actor: CoreActor, spine: dict[str, Any]) -> dict[str, Any]:
    """The spine's current version, or a 404 when none is set or a viewer may not see it."""
    if spine["current_version_id"] is None:
        raise _not_found("Spine has no current version")
    status_filter = "" if actor.roles.intersection(DRAFT_READER_ROLES) else " AND v.status = 'PUBLISHED'"
    version = (
        session.execute(
            sa.text(
                "SELECT v.id, v.content_revision, v.status FROM spine_versions v "
                "WHERE v.id = :id AND v.spine_id = :spine" + status_filter
            ),
            {"id": spine["current_version_id"], "spine": spine["id"]},
        )
        .mappings()
        .one_or_none()
    )
    if version is None:
        raise _not_found("Spine version not found")
    return dict(version)


def _rows(session, version_id: uuid.UUID) -> list[dict[str, Any]]:
    columns = ", ".join((*NATIONAL_FIELDS, "k12_fields", "certificates", "usmo_objectives"))
    result = session.execute(
        sa.text(
            f"SELECT id, row_order, {columns} FROM spine_rows "
            "WHERE spine_version_id = :version ORDER BY row_order"
        ),
        {"version": version_id},
    ).mappings()
    return [dict(row) for row in result]


def _public_row(row: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"id": str(row["id"]), "row_order": row["row_order"]}
    for field in NATIONAL_FIELDS:
        out[field] = row[field]
    # Same K-12 shape as the reference read: flattened certificates, no server provenance.
    out["k12_fields"] = public_k12(row["k12_fields"], row["certificates"])
    usmo = row["usmo_objectives"]
    out["usmo_objectives"] = list(usmo) if usmo else None
    return out


def _subject_key(value: str) -> str:
    return value.strip().casefold()


def get_spine(engine: Engine, actor: CoreActor, spine_id: uuid.UUID) -> dict[str, Any]:
    _require_reader(actor)
    with _session(engine, actor) as session, session.begin():
        spine = _readable_spine(session, actor, spine_id)
        if spine["current_version_id"] is None:
            version = None
            row_count = 0
        else:
            version = _current_version(session, actor, spine)
            row_count = len(_rows(session, version["id"]))
        return {
            "id": str(spine["id"]),
            "name": spine["name"],
            "status": spine["status"],
            "current_version_id": str(version["id"]) if version else None,
            "content_revision": version["content_revision"] if version else None,
            "row_count": row_count,
        }


def list_subjects(engine: Engine, actor: CoreActor, spine_id: uuid.UUID) -> dict[str, Any]:
    _require_reader(actor)
    with _session(engine, actor) as session, session.begin():
        spine = _readable_spine(session, actor, spine_id)
        version = _current_version(session, actor, spine)
        counts: dict[str, int] = {}
        order: list[str] = []
        for row in _rows(session, version["id"]):
            name = (row["competency_domain"] or "").strip()
            if not name:
                continue
            if name not in counts:
                order.append(name)
                counts[name] = 0
            counts[name] += 1
        return {
            "spine_id": str(spine["id"]),
            "version_id": str(version["id"]),
            "content_revision": version["content_revision"],
            "subjects": [{"subject": name, "row_count": counts[name]} for name in order],
        }


def find_rows(
    engine: Engine,
    actor: CoreActor,
    spine_id: uuid.UUID,
    *,
    subject: str | None = None,
    row_orders: list[int] | None = None,
    query: str | None = None,
) -> dict[str, Any]:
    _require_reader(actor)
    with _session(engine, actor) as session, session.begin():
        spine = _readable_spine(session, actor, spine_id)
        version = _current_version(session, actor, spine)
        wanted_orders = set(row_orders or [])
        subject_norm = _subject_key(subject) if subject and subject.strip() else None
        needle = (query or "").strip().casefold()
        matches: list[dict[str, Any]] = []
        for row in _rows(session, version["id"]):
            if (
                subject_norm is not None
                and _subject_key(row["competency_domain"] or "") != subject_norm
            ):
                continue
            if wanted_orders and row["row_order"] not in wanted_orders:
                continue
            if needle:
                haystack = " ".join(
                    (
                        row["competency_domain"] or "",
                        row["national_skill_statement"] or "",
                        row["course_id_national"] or "",
                    )
                ).casefold()
                if needle not in haystack:
                    continue
            matches.append(
                {
                    "id": str(row["id"]),
                    "row_order": row["row_order"],
                    "subject": row["competency_domain"],
                    "national_skill_statement": row["national_skill_statement"],
                }
            )
        return {
            "spine_id": str(spine["id"]),
            "version_id": str(version["id"]),
            "content_revision": version["content_revision"],
            "truncated": len(matches) > LOOKUP_CAP,
            "rows": matches[:LOOKUP_CAP],
        }


def get_rows(
    engine: Engine, actor: CoreActor, spine_id: uuid.UUID, row_ids: list[uuid.UUID]
) -> dict[str, Any]:
    _require_reader(actor)
    if len(row_ids) > LOOKUP_CAP:
        raise CoreError(
            422,
            "TOO_MANY_ROWS",
            f"At most {LOOKUP_CAP} rows can be loaded this way. "
            "Start an unpack session for a larger set.",
        )
    if not row_ids:
        raise CoreError(422, "ROWS_REQUIRED", "Choose at least one row")
    with _session(engine, actor) as session, session.begin():
        spine = _readable_spine(session, actor, spine_id)
        version = _current_version(session, actor, spine)
        by_id = {row["id"]: row for row in _rows(session, version["id"])}
        if any(row_id not in by_id for row_id in row_ids):
            raise _not_found("One or more rows are not on the current version")
        return {
            "spine_id": str(spine["id"]),
            "version_id": str(version["id"]),
            "content_revision": version["content_revision"],
            "rows": [_public_row(by_id[row_id]) for row_id in row_ids],
        }
