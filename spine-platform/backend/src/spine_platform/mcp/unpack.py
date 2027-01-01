"""Unpack cursors for the MCP server: start, read batches, progress and abort.

A cursor snapshots the source row ids of one version (the whole spine, or one subject). Only its
owner can read or move it. Opening a cursor writes a session record, not spine content. Committing a
batch changes spine rows, so it goes through human approval and is not built in this slice.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.mcp.reads import _current_version, _public_row, _readable_spine, _rows
from spine_platform.spines.core import DRAFT_READER_ROLES, CoreActor, CoreError

# Same batch size as the reference unpack tools (BATCH_SIZE).
BATCH_SIZE = 200
_WRITER_ROLES = frozenset({"CREATOR", "ADMIN"})


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def _subject_key(value: str) -> str:
    return value.strip().casefold()


def _writer_spine(session, actor: CoreActor, spine_id: uuid.UUID) -> dict[str, Any]:
    """Opening a cursor is a write-intent action: CREATOR on their own spine, or ADMIN."""
    if not actor.roles.intersection(_WRITER_ROLES):
        raise CoreError(403, "FORBIDDEN", "Not allowed to perform this action")
    spine = _readable_spine(session, actor, spine_id)
    if "CREATOR" in actor.roles:
        owner = session.execute(
            sa.text("SELECT created_by FROM spines WHERE id = :id"), {"id": spine_id}
        ).scalar_one()
        if owner != actor.user_id:
            raise CoreError(403, "FORBIDDEN", "Not allowed to perform this action")
    return spine


def _payload(record: dict[str, Any], row_count: int) -> dict[str, Any]:
    source_ids = record["source_row_ids"]
    total = len(source_ids)
    remaining = max(total - record["next_index"], 0) if record["status"] == "open" else 0
    return {
        "session_id": str(record["id"]),
        "spine_id": str(record["spine_id"]),
        "version_id": str(record["version_id"]),
        "status": record["status"],
        "subject": record["subject"],
        "committed_batches": record["next_index"] // BATCH_SIZE,
        "remaining_source_rows": remaining,
        "source_row_count": total,
        "row_count": row_count,
        "content_revision": record["content_revision"],
    }


def _owned(session, actor: CoreActor, session_id: uuid.UUID) -> dict[str, Any]:
    """Only the user who opened the cursor may use it. Anyone else gets 404."""
    row = (
        session.execute(
            sa.text(
                "SELECT id, spine_id, version_id, user_id, subject, status, source_row_ids, "
                "next_index, open_batch_id, content_revision FROM tenant_unpack_sessions "
                "WHERE id = :id AND user_id = :user"
            ),
            {"id": session_id, "user": actor.user_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise CoreError(404, "NOT_FOUND", "not found")
    record = dict(row)
    record["source_row_ids"] = [uuid.UUID(str(v)) for v in record["source_row_ids"]]
    return record


def start_session(
    engine: Engine, actor: CoreActor, spine_id: uuid.UUID, subject: str | None = None
) -> dict[str, Any]:
    requested = subject.strip() if subject and subject.strip() else None
    try:
        with _session(engine, actor) as session, session.begin():
            spine = _writer_spine(session, actor, spine_id)
            if spine["current_version_id"] is None:
                raise CoreError(404, "NOT_FOUND", "Spine has no current version")
            version = _current_version(session, actor, spine)
            if version["status"] != "DRAFT" or not actor.roles.intersection(DRAFT_READER_ROLES):
                raise CoreError(409, "NOT_PATCHABLE", "Only a draft version can be unpacked")
            session.execute(
                sa.text("SELECT 1 FROM spines WHERE id = :id FOR UPDATE"), {"id": spine_id}
            )

            existing = (
                session.execute(
                    sa.text(
                        "SELECT id, spine_id, version_id, user_id, subject, status, "
                        "source_row_ids, "
                        "next_index, open_batch_id, content_revision FROM tenant_unpack_sessions "
                        "WHERE spine_id = :spine AND status = 'open'"
                    ),
                    {"spine": spine_id},
                )
                .mappings()
                .one_or_none()
            )
            rows = _rows(session, version["id"])
            row_count = len(rows)
            if existing is not None:
                same_subject = (existing["subject"] or "") == (requested or "") or (
                    existing["subject"] is not None
                    and requested is not None
                    and _subject_key(existing["subject"]) == _subject_key(requested)
                )
                if existing["user_id"] != actor.user_id or not same_subject:
                    raise CoreError(
                        409,
                        "SESSION_OPEN",
                        "An unpack session is already open on this spine. Abort it first.",
                    )
                record = dict(existing)
                record["source_row_ids"] = [uuid.UUID(str(v)) for v in record["source_row_ids"]]
                return _payload(record, row_count)

            canonical = None
            if requested is not None:
                matched = [
                    row
                    for row in rows
                    if _subject_key(row["competency_domain"] or "") == _subject_key(requested)
                ]
                if not matched:
                    raise CoreError(422, "SUBJECT_NOT_FOUND", "No rows use that subject")
                canonical = matched[0]["competency_domain"]
                rows = matched
            source_ids = [row["id"] for row in rows]
            session_id = uuid.uuid4()
            session.execute(
                sa.text(
                    "INSERT INTO tenant_unpack_sessions (id, tenant_id, spine_id, version_id, "
                    "user_id, "
                    "subject, status, source_row_ids, next_index, open_batch_id, content_revision) "
                    "VALUES (:id, :tenant, :spine, :version, :user, :subject, :status, "
                    "CAST(:ids AS jsonb), 0, :batch, :revision)"
                ),
                {
                    "id": session_id,
                    "tenant": actor.tenant_id,
                    "spine": spine_id,
                    "version": version["id"],
                    "user": actor.user_id,
                    "subject": canonical,
                    "status": "open" if source_ids else "completed",
                    "ids": json.dumps([str(v) for v in source_ids]),
                    "batch": uuid.uuid4() if source_ids else None,
                    "revision": version["content_revision"],
                },
            )
            record = _owned(session, actor, session_id)
            return _payload(record, row_count)
    except IntegrityError as exc:
        # The partial unique index is the last guard against two open cursors on one spine.
        raise CoreError(
            409, "SESSION_OPEN", "An unpack session is already open on this spine."
        ) from exc


def get_next_batch(engine: Engine, actor: CoreActor, session_id: uuid.UUID) -> dict[str, Any]:
    with _session(engine, actor) as session, session.begin():
        record = _owned(session, actor, session_id)
        if record["status"] != "open":
            return _empty_batch(record)
        source_ids = record["source_row_ids"]
        if record["next_index"] >= len(source_ids):
            session.execute(
                sa.text(
                    "UPDATE tenant_unpack_sessions SET status = 'completed', open_batch_id = NULL "
                    "WHERE id = :id"
                ),
                {"id": session_id},
            )
            record.update(status="completed", open_batch_id=None)
            return _empty_batch(record)
        batch_ids = source_ids[record["next_index"] : record["next_index"] + BATCH_SIZE]
        batch_id = record["open_batch_id"]
        if batch_id is None:
            batch_id = uuid.uuid4()
            session.execute(
                sa.text("UPDATE tenant_unpack_sessions SET open_batch_id = :b WHERE id = :id"),
                {"b": batch_id, "id": session_id},
            )
        by_id = {row["id"]: row for row in _rows(session, record["version_id"])}
        if any(row_id not in by_id for row_id in batch_ids):
            raise CoreError(
                409,
                "VERSION_CONFLICT",
                "A source row in this batch was removed. Abort the session and start again.",
            )
        return {
            "session_id": str(session_id),
            "batch_id": str(batch_id),
            "batch_index": record["next_index"] // BATCH_SIZE + 1,
            "subject": record["subject"],
            "content_revision": record["content_revision"],
            "batch_size": len(batch_ids),
            "remaining_source_rows": len(source_ids) - record["next_index"],
            "rows": [_public_row(by_id[row_id]) for row_id in batch_ids],
        }


def _empty_batch(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "session_id": str(record["id"]),
        "status": record["status"],
        "batch_id": None,
        "batch_index": None,
        "subject": record["subject"],
        "content_revision": record["content_revision"],
        "batch_size": 0,
        "remaining_source_rows": 0,
        "rows": [],
    }


def progress(engine: Engine, actor: CoreActor, session_id: uuid.UUID) -> dict[str, Any]:
    with _session(engine, actor) as session, session.begin():
        record = _owned(session, actor, session_id)
        spine = _readable_spine(session, actor, record["spine_id"])
        version = _current_version(session, actor, spine) if spine["current_version_id"] else None
        row_count = len(_rows(session, version["id"])) if version else 0
        return _payload(record, row_count)


def abort_session(engine: Engine, actor: CoreActor, session_id: uuid.UUID) -> dict[str, Any]:
    with _session(engine, actor) as session, session.begin():
        record = _owned(session, actor, session_id)
        if record["status"] == "open":
            session.execute(
                sa.text(
                    "UPDATE tenant_unpack_sessions SET status = 'aborted', open_batch_id = NULL "
                    "WHERE id = :id"
                ),
                {"id": session_id},
            )
            record["status"] = "aborted"
        return {"session_id": str(session_id), "status": record["status"]}
