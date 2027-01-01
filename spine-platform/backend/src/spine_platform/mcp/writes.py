"""Governed MCP row writes: propose, then a human approves the exact change, then apply.

Nothing here writes spine rows until a human approval exists (INV-3, INV-6). The proposal stores
the requested change. The approval must match it exactly. The apply runs on the human approver
role, and the database guard (migration 0028) allows row writes only for the rows the approval
names. Approval by the requester is refused (four-eyes).
"""

from __future__ import annotations

import json
import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from spine_platform.agents import governance
from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.export.national import NATIONAL_FIELDS, NATIONAL_HEADER
from spine_platform.k12.fields import resolve_row
from spine_platform.mcp import reads, rowcols
from spine_platform.mcp.unpack import _writer_spine
from spine_platform.spines.authoring import validate_fields
from spine_platform.spines.core import CoreActor, CoreError

AGENT_NAME = "mcp"
ACTION = "MCP_WRITE"
OPERATION_UPDATE = "update_rows"
OPERATION_DELETE = "delete_subjects"
OPERATION_REPLACE = "replace_rows"
OPERATION_COMMIT = "commit_batch"
OPERATIONS = (OPERATION_UPDATE, OPERATION_DELETE, OPERATION_REPLACE, OPERATION_COMMIT)
AUDIT_SUBJECTS_DELETED = "MCP_SUBJECTS_DELETED"
AUDIT_ROWS_UPDATED = "MCP_ROWS_UPDATED"
_HEADER_FOR = dict(zip(NATIONAL_FIELDS, NATIONAL_HEADER, strict=True))


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def _clean_rows(rows: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Every row needs its id and every national field. Values go through the REST validation."""
    if not rows:
        raise CoreError(422, "ROWS_REQUIRED", "Choose at least one row")
    if len(rows) > reads.LOOKUP_CAP:
        raise CoreError(
            422,
            "TOO_MANY_ROWS",
            f"At most {reads.LOOKUP_CAP} rows can be updated this way. Start an unpack session.",
        )
    cleaned: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in rows:
        if not isinstance(item, dict) or not item.get("id"):
            raise CoreError(422, "ROW_ID_REQUIRED", "update_rows only changes existing rows")
        try:
            row_id = str(uuid.UUID(str(item["id"])))
        except ValueError as exc:
            raise CoreError(422, "VALIDATION_FAILED", "row id is not a UUID") from exc
        if row_id in seen:
            raise CoreError(422, "DUPLICATE_ROW_ID", "the same row id appears twice")
        seen.add(row_id)
        missing = [name for name in NATIONAL_FIELDS if name not in item]
        if missing:
            raise CoreError(422, "VALIDATION_FAILED", f"missing fields: {', '.join(missing)}")
        extra = [
            key
            for key in item
            if key not in ("id", "k12_fields", "usmo_objectives") and key not in NATIONAL_FIELDS
        ]
        if extra:
            raise CoreError(422, "VALIDATION_FAILED", f"unknown fields: {', '.join(extra)}")
        raw = {_HEADER_FOR[name]: str(item[name]) for name in NATIONAL_FIELDS}
        values = validate_fields(raw)
        if not values["course_id_national"]:
            raise CoreError(422, "VALIDATION_FAILED", "Course_ID_National cannot be empty")
        values["suggested_instr_hours"] = str(int(values["suggested_instr_hours"] or 0))
        for key in ("k12_fields", "usmo_objectives"):
            if key in item:
                values[key] = item[key]
        cleaned.append({"id": row_id, **values})
    return sorted(cleaned, key=lambda row: row["id"])


def propose_update_rows(
    engine: Engine,
    actor: CoreActor,
    spine_id: uuid.UUID,
    expected_revision: int,
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Record the requested overwrite for approval. Writes no spine rows."""
    cleaned = _clean_rows(rows)
    with _session(engine, actor) as session, session.begin():
        spine = _writer_spine(session, actor, spine_id)
        if spine["current_version_id"] is None:
            raise CoreError(404, "NOT_FOUND", "Spine has no current version")
        version = reads._current_version(session, actor, spine)
        if version["status"] != "DRAFT":
            raise CoreError(409, "NOT_PATCHABLE", "Only a draft version can be changed")
        if version["content_revision"] != expected_revision:
            raise CoreError(409, "CONFLICT", "content changed since it was read; reload and retry")
        open_cursor = session.execute(
            sa.text("SELECT 1 FROM tenant_unpack_sessions WHERE spine_id = :s AND status = 'open'"),
            {"s": spine_id},
        ).first()
        if open_cursor is not None:
            raise CoreError(
                409, "SESSION_OPEN", "An unpack session is open. Finish or abort it first."
            )
        stored = {
            str(row["id"]): dict(row)
            for row in session.execute(
                sa.text(
                    "SELECT id, course_id_national, k12_fields, certificates, usmo_objectives "
                    "FROM spine_rows WHERE spine_version_id = :v"
                ),
                {"v": version["id"]},
            ).mappings()
        }
        existing = {row_id: str(row["course_id_national"]) for row_id, row in stored.items()}
        for item in cleaned:
            if item["id"] not in existing:
                raise CoreError(404, "NOT_FOUND", "One or more rows are not on the current version")
            item.update(resolve_row(item, stored[item["id"]]))
        courses = [item["course_id_national"] for item in cleaned]
        if len(set(courses)) != len(courses):
            raise CoreError(409, "CONFLICT", "Course_ID_National repeats within the request")
        updated = {item["id"] for item in cleaned}
        for row_id, course in existing.items():
            if row_id not in updated and course in courses:
                raise CoreError(
                    409, "CONFLICT", "Course_ID_National already exists in this version"
                )

    change = {
        "operation": OPERATION_UPDATE,
        "spine_id": str(spine_id),
        "version_id": str(version["id"]),
        "requested_by": str(actor.user_id),
        "rows": cleaned,
    }
    ref = governance.propose(
        engine,
        tenant_id=actor.tenant_id,
        agent_name=AGENT_NAME,
        action=ACTION,
        resource_type="spine_version",
        resource_id=str(version["id"]),
        expected_revision=expected_revision,
        change=change,
    )
    return {
        "proposal_id": str(ref.id),
        "proposal_hash": ref.proposal_hash,
        "status": "PENDING_APPROVAL",
        "operation": OPERATION_UPDATE,
        "row_count": len(cleaned),
        "change": change,
    }


def _apply_update(
    session: Any, change: dict[str, Any], *, proposal_id: uuid.UUID, actor: CoreActor
) -> None:
    """Write the approved rows inside commit_approved's transaction, under the approver role."""
    session.execute(
        sa.text("SELECT set_config('app.apply_proposal_id', :id, true)"),
        {"id": str(proposal_id)},
    )
    version_id = uuid.UUID(change["version_id"])
    for item in change["rows"]:
        try:
            result = session.execute(
                sa.text(
                    f"UPDATE spine_rows SET {rowcols.update_assignments()} "
                    "WHERE tenant_id = current_tenant_id() "
                    "AND id = :row AND spine_version_id = :version"
                ),
                {**rowcols.sql_values(item), "row": uuid.UUID(item["id"]), "version": version_id},
            )
        except IntegrityError as exc:
            raise governance.GovernanceError(
                "CONFLICT", "Course_ID_National already exists in this version", 409
            ) from exc
        if result.rowcount != 1:
            raise governance.GovernanceError("ROW_NOT_FOUND", "row not found in this version", 409)
    session.execute(
        sa.text("UPDATE spine_versions SET content_revision = content_revision + 1 WHERE id = :v"),
        {"v": version_id},
    )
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
            "action": AUDIT_ROWS_UPDATED,
            "entity": str(version_id),
            "spine": uuid.UUID(change["spine_id"]),
            "version": version_id,
            "details": json.dumps(
                {"proposal_id": str(proposal_id), "row_count": len(change["rows"])}
            ),
        },
    )


def propose_delete_subjects(
    engine: Engine,
    actor: CoreActor,
    spine_id: uuid.UUID,
    expected_revision: int,
    subjects: list[str],
) -> dict[str, Any]:
    """Record the requested subject deletion for approval. Writes no spine rows."""
    requested: list[str] = []
    seen: set[str] = set()
    for name in subjects or []:
        text = name.strip() if isinstance(name, str) else ""
        if text and text.casefold() not in seen:
            seen.add(text.casefold())
            requested.append(text)
    if not requested:
        raise CoreError(422, "SUBJECTS_REQUIRED", "Choose at least one subject")
    with _session(engine, actor) as session, session.begin():
        spine = _writer_spine(session, actor, spine_id)
        if spine["current_version_id"] is None:
            raise CoreError(404, "NOT_FOUND", "Spine has no current version")
        version = reads._current_version(session, actor, spine)
        if version["status"] != "DRAFT":
            raise CoreError(409, "NOT_PATCHABLE", "Only a draft version can be changed")
        if version["content_revision"] != expected_revision:
            raise CoreError(409, "CONFLICT", "content changed since it was read; reload and retry")
        if (
            session.execute(
                sa.text(
                    "SELECT 1 FROM tenant_unpack_sessions WHERE spine_id = :s AND status = 'open'"
                ),
                {"s": spine_id},
            ).first()
            is not None
        ):
            raise CoreError(
                409, "SESSION_OPEN", "An unpack session is open. Finish or abort it first."
            )
        rows = session.execute(
            sa.text(
                "SELECT id, competency_domain FROM spine_rows WHERE spine_version_id = :v "
                "ORDER BY row_order"
            ),
            {"v": version["id"]},
        ).all()
    by_key: dict[str, str] = {}
    for _, domain in rows:
        key = (domain or "").strip().casefold()
        if key and key not in by_key:
            by_key[key] = (domain or "").strip()
    unknown = [name for name in requested if name.casefold() not in by_key]
    if unknown:
        raise CoreError(422, "SUBJECT_NOT_FOUND", "No rows use that subject: " + ", ".join(unknown))
    chosen = {name.casefold() for name in requested}
    names = [by_key[name.casefold()] for name in requested]
    row_ids = [
        str(row_id) for row_id, domain in rows if (domain or "").strip().casefold() in chosen
    ]
    kept_ids = [
        str(row_id) for row_id, domain in rows if (domain or "").strip().casefold() not in chosen
    ]
    change = {
        "operation": OPERATION_DELETE,
        "spine_id": str(spine_id),
        "version_id": str(version["id"]),
        "requested_by": str(actor.user_id),
        "subjects": names,
        "row_ids": sorted(row_ids),
        "kept_row_ids": kept_ids,
    }
    ref = governance.propose(
        engine,
        tenant_id=actor.tenant_id,
        agent_name=AGENT_NAME,
        action=ACTION,
        resource_type="spine_version",
        resource_id=str(version["id"]),
        expected_revision=expected_revision,
        change=change,
    )
    return {
        "proposal_id": str(ref.id),
        "proposal_hash": ref.proposal_hash,
        "status": "PENDING_APPROVAL",
        "operation": OPERATION_DELETE,
        "row_count": len(row_ids),
        "change": change,
    }


def _apply_delete(
    session: Any, change: dict[str, Any], *, proposal_id: uuid.UUID, actor: CoreActor
) -> None:
    """Delete the approved rows, then renumber the kept rows, in commit_approved's transaction."""
    session.execute(
        sa.text("SELECT set_config('app.apply_proposal_id', :id, true)"),
        {"id": str(proposal_id)},
    )
    version_id = uuid.UUID(change["version_id"])
    for row_id in change["row_ids"]:
        try:
            result = session.execute(
                sa.text(
                    "DELETE FROM spine_rows WHERE tenant_id = current_tenant_id() "
                    "AND id = :row AND spine_version_id = :version"
                ),
                {"row": uuid.UUID(row_id), "version": version_id},
            )
        except IntegrityError as exc:
            raise governance.GovernanceError(
                "CONFLICT", "a row to delete is still referenced by another record", 409
            ) from exc
        if result.rowcount != 1:
            raise governance.GovernanceError("ROW_NOT_FOUND", "row not found in this version", 409)
    current = [
        str(row_id)
        for (row_id,) in session.execute(
            sa.text("SELECT id FROM spine_rows WHERE spine_version_id = :v ORDER BY row_order"),
            {"v": version_id},
        )
    ]
    if current != change["kept_row_ids"]:
        raise governance.GovernanceError("REVISION_CONFLICT", "rows changed since proposal", 409)
    # Two steps so the row_order values never collide while they are renumbered.
    for index, row_id in enumerate(current, start=1):
        session.execute(
            sa.text(
                "UPDATE spine_rows SET row_order = :o WHERE id = :id AND spine_version_id = :v"
            ),
            {"o": -(1_000_000 + index), "id": uuid.UUID(row_id), "v": version_id},
        )
    for index, row_id in enumerate(current, start=1):
        session.execute(
            sa.text(
                "UPDATE spine_rows SET row_order = :o WHERE id = :id AND spine_version_id = :v"
            ),
            {"o": index, "id": uuid.UUID(row_id), "v": version_id},
        )
    session.execute(
        sa.text("UPDATE spine_versions SET content_revision = content_revision + 1 WHERE id = :v"),
        {"v": version_id},
    )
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
            "action": AUDIT_SUBJECTS_DELETED,
            "entity": str(version_id),
            "spine": uuid.UUID(change["spine_id"]),
            "version": version_id,
            "details": json.dumps(
                {
                    "proposal_id": str(proposal_id),
                    "subjects": change["subjects"],
                    "deleted_count": len(change["row_ids"]),
                }
            ),
        },
    )


def _apply_change(
    session: Any, change: dict[str, Any], *, proposal_id: uuid.UUID, actor: CoreActor
) -> None:
    operation = change.get("operation")
    if operation == OPERATION_DELETE:
        _apply_delete(session, change, proposal_id=proposal_id, actor=actor)
    elif operation in (OPERATION_REPLACE, OPERATION_COMMIT):
        # Imported here: the replace module imports this one.
        from spine_platform.mcp import replace

        replace.apply_span(session, change, proposal_id=proposal_id, actor=actor)
    else:
        _apply_update(session, change, proposal_id=proposal_id, actor=actor)


def apply_update(
    api_engine: Engine, human_engine: Engine, actor: CoreActor, proposal_id: uuid.UUID
) -> dict[str, Any]:
    """Apply one approved MCP_WRITE proposal. Refused for the requester (four-eyes)."""
    with _session(human_engine, actor) as session, session.begin():
        proposal = (
            session.execute(
                sa.text(
                    "SELECT agent_name, action, resource_type, resource_id, change "
                    "FROM action_proposals WHERE id = :id"
                ),
                {"id": proposal_id},
            )
            .mappings()
            .one_or_none()
        )
        if proposal is None:
            raise CoreError(404, "NOT_FOUND", "not found")
        if (
            proposal["agent_name"] != AGENT_NAME
            or proposal["action"] != ACTION
            or proposal["resource_type"] != "spine_version"
        ):
            raise CoreError(409, "NOT_APPLICABLE", "this proposal is not an MCP row write")
        change = proposal["change"]
        if change.get("operation") not in OPERATIONS:
            raise CoreError(409, "NOT_APPLICABLE", "this MCP write operation cannot be applied yet")
        if change.get("requested_by") == str(actor.user_id):
            raise CoreError(403, "SELF_APPROVAL", "the requester cannot approve their own change")
        version_id = uuid.UUID(proposal["resource_id"])
        current = session.execute(
            sa.text("SELECT content_revision FROM spine_versions WHERE id = :id"),
            {"id": version_id},
        ).scalar_one()
    try:
        governance.commit_approved(
            human_engine,
            tenant_id=actor.tenant_id,
            proposal_id=proposal_id,
            current_revision=int(current),
            apply=lambda session, c: _apply_change(
                session, c, proposal_id=proposal_id, actor=actor
            ),
            actor_id=actor.user_id,
        )
    except governance.GovernanceError as exc:
        raise CoreError(exc.status_code, exc.code, exc.message) from exc
    return {
        "proposal_id": str(proposal_id),
        "status": "APPLIED",
        "written_count": len(change.get("rows") or change.get("row_ids") or []),
        "content_revision": int(current) + 1,
    }
