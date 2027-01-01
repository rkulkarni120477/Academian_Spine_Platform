"""Spine core read and create (Phase E, route port slice 3).

Rules mirror the reference app/services/spine/authoring.py:
- readers: CREATOR, ADMIN and SME_REVIEWER see drafts. VIEWER sees only spines with a
  PUBLISHED version.
- create: ADMIN and CREATOR. The creator owns the spine. Version 1 is a DRAFT.
- Every query runs in a TenantSession, so forced RLS applies even without a tenant filter.

Known differences from the reference, recorded in DECISIONS-LOG.md:
- Row fields are the 14 national columns only. The reference exposes all 233 CRE fields.
- The reference title is stored as the target `spines.name` column.
- Row content_revision is the version's content_revision (target rows have none).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.export.national import NATIONAL_FIELDS, NATIONAL_HEADER

READER_ROLES = frozenset({"CREATOR", "ADMIN", "SME_REVIEWER", "VIEWER"})
DRAFT_READER_ROLES = frozenset({"CREATOR", "ADMIN", "SME_REVIEWER"})
WRITER_ROLES = frozenset({"CREATOR", "ADMIN"})


class CoreError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


@dataclass(frozen=True)
class CoreActor:
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    role: str
    roles: frozenset[str] = None

    def __post_init__(self):
        if self.roles is None:
            object.__setattr__(self, "roles", frozenset({self.role}))


def _not_found() -> CoreError:
    return CoreError(404, "NOT_FOUND", "not found")


def _forbidden() -> CoreError:
    return CoreError(403, "FORBIDDEN", "forbidden")


def _require_reader(actor: CoreActor) -> None:
    if not actor.roles.intersection(READER_ROLES):
        raise _forbidden()


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def _published_clause(actor: CoreActor) -> str:
    """Viewers may see only spines that have a published version."""
    if actor.roles.intersection(DRAFT_READER_ROLES):
        return ""
    return (
        " AND EXISTS (SELECT 1 FROM spine_versions v WHERE v.spine_id = s.id "
        "AND v.status = 'PUBLISHED')"
    )


def list_spines(engine: Engine, actor: CoreActor) -> list[dict]:
    _require_reader(actor)
    with _session(engine, actor) as session, session.begin():
        rows = session.execute(
            sa.text(
                "SELECT s.id, s.name AS title, s.created_by, s.status AS latest_status "
                "FROM spines s WHERE TRUE"
                + _published_clause(actor)
                + " ORDER BY s.created_at DESC"
            )
        ).mappings()
        return [dict(row) for row in rows]


def get_spine(engine: Engine, actor: CoreActor, spine_id: uuid.UUID) -> dict:
    _require_reader(actor)
    with _session(engine, actor) as session, session.begin():
        row = (
            session.execute(
                sa.text(
                    "SELECT s.id, s.name AS title, s.created_by FROM spines s WHERE s.id = :id"
                    + _published_clause(actor)
                ),
                {"id": spine_id},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise _not_found()
        return dict(row)


def list_versions(engine: Engine, actor: CoreActor, spine_id: uuid.UUID) -> list[dict]:
    _require_reader(actor)
    with _session(engine, actor) as session, session.begin():
        spine = session.execute(
            sa.text("SELECT s.id FROM spines s WHERE s.id = :id" + _published_clause(actor)),
            {"id": spine_id},
        ).one_or_none()
        if spine is None:
            raise _not_found()
        status_filter = "" if actor.roles.intersection(DRAFT_READER_ROLES) else " AND v.status = 'PUBLISHED'"
        rows = session.execute(
            sa.text(
                "SELECT v.id, v.spine_id, v.version_number, v.status, "
                "v.content_revision FROM spine_versions v WHERE v.spine_id = :spine"
                + status_filter
                + " ORDER BY v.version_number"
            ),
            {"spine": spine_id},
        ).mappings()
        return [dict(row) for row in rows]


def create_spine(engine: Engine, actor: CoreActor, title: str) -> dict:
    if not actor.roles.intersection(WRITER_ROLES):
        raise _forbidden()
    clean = title.strip()
    if not 1 <= len(clean) <= 255:
        raise CoreError(422, "INVALID_INPUT", "title must be 1 to 255 characters")
    spine_id = uuid.uuid4()
    version_id = uuid.uuid4()
    with _session(engine, actor) as session, session.begin():
        # Required NOT NULL columns without a database default take the same empty values the
        # reference uses for a new spine; catalog and source fields are filled in later.
        session.execute(
            sa.text(
                "INSERT INTO spines (id, tenant_id, name, cluster, cluster_code, pathway, "
                "pathway_code, created_by) VALUES (:id, :tenant, :name, '', '', '', '', :user)"
            ),
            {"id": spine_id, "tenant": actor.tenant_id, "name": clean, "user": actor.user_id},
        )
        session.execute(
            sa.text(
                "INSERT INTO spine_versions (id, tenant_id, spine_id, version_number, status, "
                "created_by) VALUES (:id, :tenant, :spine, 1, 'DRAFT', :user)"
            ),
            {"id": version_id, "tenant": actor.tenant_id, "spine": spine_id, "user": actor.user_id},
        )
        session.execute(
            sa.text("UPDATE spines SET current_version_id = :version WHERE id = :id"),
            {"version": version_id, "id": spine_id},
        )
    return {"id": spine_id, "title": clean, "created_by": actor.user_id}


def list_rows(engine: Engine, actor: CoreActor, spine_id: uuid.UUID, version_id: uuid.UUID):
    _require_reader(actor)
    with _session(engine, actor) as session, session.begin():
        version = (
            session.execute(
                sa.text(
                    "SELECT v.id, v.content_revision, v.status FROM spine_versions v "
                    "JOIN spines s ON s.id = v.spine_id WHERE v.id = :version AND s.id = :spine"
                    + _published_clause(actor)
                ),
                {"version": version_id, "spine": spine_id},
            )
            .mappings()
            .one_or_none()
        )
        if version is None:
            raise _not_found()
        if not actor.roles.intersection(DRAFT_READER_ROLES) and version["status"] != "PUBLISHED":
            raise _not_found()
        columns = ", ".join(NATIONAL_FIELDS)
        rows = session.execute(
            sa.text(
                f"SELECT id, row_order, {columns} FROM spine_rows "
                "WHERE spine_version_id = :version ORDER BY row_order"
            ),
            {"version": version_id},
        ).mappings()
        return [
            {
                "id": row["id"],
                "position": row["row_order"],
                "content_revision": version["content_revision"],
                "fields": {
                    header: str(row[field])
                    for header, field in zip(NATIONAL_HEADER, NATIONAL_FIELDS, strict=True)
                },
            }
            for row in rows
        ]
