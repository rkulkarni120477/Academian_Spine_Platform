"""Governed span writes for MCP: replace_selected_rows and commit_batch (Phase G).

A span write replaces a set of source rows with a payload. The plan (which rows are deleted,
inserted, updated and renumbered, and the course IDs of new rows) is computed at proposal time and
stored in the proposal. The approver's apply must match that plan. Nothing is written until a human
approves it (INV-3, INV-6). The database guard (migration 0033) limits the approver role to the rows
the approved plan names.

Rules follow the reference's _replace_span: source rows missing from the payload are deleted, rows
without an id are new and get fresh course IDs, kept rows keep their order, and the written rows
sit where the first source row was.
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from spine_platform.agents import governance
from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.export.national import NATIONAL_FIELDS
from spine_platform.k12.fields import resolve_row
from spine_platform.mcp import reads, rowcols, writes
from spine_platform.mcp.unpack import BATCH_SIZE, _owned, _writer_spine
from spine_platform.spines.authoring import validate_fields
from spine_platform.spines.core import CoreActor, CoreError

OPERATION_REPLACE = writes.OPERATION_REPLACE
OPERATION_COMMIT = writes.OPERATION_COMMIT
AUDIT_ROWS_REPLACED = "MCP_ROWS_REPLACED"
AUDIT_BATCH_COMMITTED = "MCP_BATCH_COMMITTED"
PROFILE_K12 = "k12-usmo-v2"
# Placeholder that passes field validation for new rows. Their real course ID is allocated below.
PENDING_COURSE = "PENDING-ALLOCATION"
# Inserted rows get row_order values far from the renumbered range, so they never collide.
_INSERT_ORDER_BASE = -2_000_000


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def _uuid_list(values: list[Any], field: str) -> list[str]:
    if not values:
        raise CoreError(422, "ROWS_REQUIRED", "Choose at least one source row")
    if len(values) > reads.LOOKUP_CAP:
        raise CoreError(
            422,
            "TOO_MANY_ROWS",
            f"At most {reads.LOOKUP_CAP} source rows can be replaced this way. "
            "Start an unpack session for a larger set.",
        )
    out: list[str] = []
    seen: set[str] = set()
    for value in values:
        try:
            text = str(uuid.UUID(str(value)))
        except ValueError as exc:
            raise CoreError(422, "VALIDATION_FAILED", f"{field} is not a UUID") from exc
        if text in seen:
            raise CoreError(422, "DUPLICATE_ROW_ID", "the same row id appears twice")
        seen.add(text)
        out.append(text)
    return out


def _clean_span_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Payload rows. An id means an existing row. No id means a new row, which gets a fresh
    course ID. Every national field is required (the same contract as update_rows)."""
    if not rows:
        raise CoreError(422, "ROWS_REQUIRED", "Choose at least one row")
    if len(rows) > reads.LOOKUP_CAP:
        raise CoreError(
            422,
            "TOO_MANY_ROWS",
            f"At most {reads.LOOKUP_CAP} rows can be written this way. "
            "Start an unpack session for a larger set.",
        )
    cleaned: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in rows:
        if not isinstance(item, dict):
            raise CoreError(422, "VALIDATION_FAILED", "each row must be an object")
        row_id: str | None = None
        if item.get("id"):
            try:
                row_id = str(uuid.UUID(str(item["id"])))
            except ValueError as exc:
                raise CoreError(422, "VALIDATION_FAILED", "row id is not a UUID") from exc
            if row_id in seen:
                raise CoreError(422, "DUPLICATE_ROW_ID", "the same row id appears twice")
            seen.add(row_id)
        missing = [name for name in NATIONAL_FIELDS if name not in item]
        if missing and not (row_id is None and missing == ["course_id_national"]):
            raise CoreError(422, "VALIDATION_FAILED", f"missing fields: {', '.join(missing)}")
        extra = [
            key
            for key in item
            if key not in ("id", "k12_fields", "usmo_objectives") and key not in NATIONAL_FIELDS
        ]
        if extra:
            raise CoreError(422, "VALIDATION_FAILED", f"unknown fields: {', '.join(extra)}")
        raw_values = {name: str(item.get(name, "")) for name in NATIONAL_FIELDS}
        if row_id is None:
            raw_values["course_id_national"] = PENDING_COURSE
        values = validate_fields(
            {writes._HEADER_FOR[name]: raw_values[name] for name in NATIONAL_FIELDS}
        )
        if not values["course_id_national"]:
            raise CoreError(422, "VALIDATION_FAILED", "Course_ID_National cannot be empty")
        values["suggested_instr_hours"] = str(int(values["suggested_instr_hours"] or 0))
        for key in ("k12_fields", "usmo_objectives"):
            if key in item:
                values[key] = item[key]
        cleaned.append({"id": row_id, "new": row_id is None, **values})
    return cleaned


def _allocate_course_ids(spine: dict[str, Any], occupied: list[str], count: int) -> list[str]:
    """Next course IDs after the highest existing number for this cluster and pathway.

    Matches the reference: K-12 spines use K12-<cluster>-<pathway>-NNN, others
    CTE-<cluster>-<pathway>-NNN.
    """
    if count <= 0:
        return []
    family = "K12" if (spine["output_profile"] or "") == PROFILE_K12 else "CTE"
    prefix = f"{family}-{spine['cluster_code']}-{spine['pathway_code']}-"
    pattern = re.compile(rf"^{re.escape(prefix)}(\d+)$")
    highest = 0
    for value in occupied:
        match = pattern.match(value.strip())
        if match:
            highest = max(highest, int(match.group(1)))
    return [f"{prefix}{highest + offset:03d}" for offset in range(1, count + 1)]


def _ordered_rows(session, version_id: uuid.UUID) -> list[dict[str, Any]]:
    return [
        {
            "id": str(row["id"]),
            "course_id_national": str(row["course_id_national"] or ""),
            "competency_domain": row["competency_domain"] or "",
            "k12_fields": row["k12_fields"],
            "certificates": row["certificates"],
            "usmo_objectives": row["usmo_objectives"],
        }
        for row in session.execute(
            sa.text(
                "SELECT id, course_id_national, competency_domain, k12_fields, certificates, "
                "usmo_objectives FROM spine_rows WHERE spine_version_id = :v ORDER BY row_order"
            ),
            {"v": version_id},
        ).mappings()
    ]


def _spine_codes(session, spine_id: uuid.UUID) -> dict[str, Any]:
    return dict(
        session.execute(
            sa.text("SELECT cluster_code, pathway_code, output_profile FROM spines WHERE id = :id"),
            {"id": spine_id},
        )
        .mappings()
        .one()
    )


def _plan_span(
    ordered: list[dict[str, Any]],
    source_ids: list[str],
    items: list[dict[str, Any]],
    spine: dict[str, Any],
    *,
    subject: str | None,
) -> dict[str, Any]:
    """Work out the span change. Pure: reads the rows it is given and writes nothing."""
    by_id = {row["id"]: row for row in ordered}
    if any(sid not in by_id for sid in source_ids):
        raise CoreError(409, "VERSION_CONFLICT", "A source row no longer exists on this version")
    source_set = set(source_ids)
    payload_ids = [item["id"] for item in items if item["id"] is not None]
    if any(pid not in source_set for pid in payload_ids):
        raise CoreError(
            422, "ROW_NOT_IN_BATCH", "A replacement row id is outside the selected rows"
        )

    first_pos = next(index for index, row in enumerate(ordered) if row["id"] in source_set)
    kept = [row for row in ordered if row["id"] not in source_set]
    insert_at = sum(1 for row in ordered[:first_pos] if row["id"] not in source_set)
    payload_set = set(payload_ids)
    removed = sorted(sid for sid in source_ids if sid not in payload_set)

    # Occupied course IDs: kept rows plus the current course IDs of payload rows that exist.
    occupied = [row["course_id_national"] for row in kept]
    occupied += [by_id[pid]["course_id_national"] for pid in payload_ids]
    fresh = iter(_allocate_course_ids(spine, occupied, sum(1 for i in items if i["id"] is None)))

    written: list[dict[str, Any]] = []
    subject_key = subject.strip().casefold() if subject else None
    for item in items:
        row = dict(item)
        stored_row = by_id.get(row["id"]) if row["id"] is not None else None
        if row["id"] is None:
            row["id"] = str(uuid.uuid4())
            row["course_id_national"] = next(fresh)
        row.update(resolve_row(row, stored_row))
        if subject is not None:
            if row["competency_domain"].strip().casefold() != subject_key:
                raise CoreError(
                    422,
                    "SUBJECT_MISMATCH",
                    f"Rows in this batch must use the subject '{subject}'",
                )
            row["competency_domain"] = subject
        written.append(row)

    final_courses = [row["course_id_national"] for row in kept] + [
        row["course_id_national"] for row in written
    ]
    if len(set(final_courses)) != len(final_courses):
        raise CoreError(409, "CONFLICT", "Course_ID_National already exists in this version")

    written_ids = [row["id"] for row in written]
    final_order = (
        [row["id"] for row in kept[:insert_at]]
        + written_ids
        + [row["id"] for row in kept[insert_at:]]
    )
    return {
        "written": written,
        "removed_ids": removed,
        "kept_ids": [row["id"] for row in kept],
        "new_ids": [row["id"] for row in written if row["new"]],
        "final_order": final_order,
        "base_order": [row["id"] for row in ordered],
    }


def _change(
    operation: str,
    spine_id: uuid.UUID,
    version_id: uuid.UUID,
    actor: CoreActor,
    source_ids: list[str],
    plan: dict[str, Any],
) -> dict[str, Any]:
    return {
        "operation": operation,
        "spine_id": str(spine_id),
        "version_id": str(version_id),
        "requested_by": str(actor.user_id),
        "source_row_ids": source_ids,
        "base_order": plan["base_order"],
        "row_ids": plan["removed_ids"],
        "kept_row_ids": plan["kept_ids"],
        "new_row_ids": plan["new_ids"],
        "final_order": plan["final_order"],
        "rows": plan["written"],
    }


def _proposal(engine: Engine, actor: CoreActor, spine_id: uuid.UUID, version, change, *, count):
    ref = governance.propose(
        engine,
        tenant_id=actor.tenant_id,
        agent_name=writes.AGENT_NAME,
        action=writes.ACTION,
        resource_type="spine_version",
        resource_id=str(version["id"]),
        expected_revision=version["content_revision"],
        change=change,
    )
    return {
        "proposal_id": str(ref.id),
        "proposal_hash": ref.proposal_hash,
        "status": "PENDING_APPROVAL",
        "operation": change["operation"],
        "row_count": count,
        "change": change,
    }


def propose_replace_rows(
    engine: Engine,
    actor: CoreActor,
    spine_id: uuid.UUID,
    expected_revision: int,
    source_row_ids: list[Any],
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Record the requested replacement for approval. Writes no spine rows."""
    sources = _uuid_list(source_row_ids, "source_row_id")
    items = _clean_span_rows(rows)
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
        plan = _plan_span(
            _ordered_rows(session, version["id"]),
            sources,
            items,
            _spine_codes(session, spine_id),
            subject=None,
        )
    change = _change(OPERATION_REPLACE, spine_id, version["id"], actor, sources, plan)
    return _proposal(engine, actor, spine_id, version, change, count=len(plan["written"]))


def propose_commit_batch(
    engine: Engine,
    actor: CoreActor,
    session_id: uuid.UUID,
    batch_id: uuid.UUID,
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Record the batch commit for approval. Writes no spine rows and does not move the cursor."""
    items = _clean_span_rows(rows)
    with _session(engine, actor) as session, session.begin():
        record = _owned(session, actor, session_id)
        if record["status"] != "open":
            raise CoreError(409, "SESSION_NOT_OPEN", "This unpack session is not open")
        if record["open_batch_id"] is None or record["open_batch_id"] != batch_id:
            raise CoreError(
                409,
                "BATCH_ALREADY_COMMITTED",
                "This is not the open batch. Call get_next_batch for the current batch.",
            )
        spine = _writer_spine(session, actor, record["spine_id"])
        version = reads._current_version(session, actor, spine)
        if version["id"] != record["version_id"]:
            raise CoreError(
                409,
                "VERSION_CONFLICT",
                "The spine version changed. Abort the session and start again.",
            )
        if version["status"] != "DRAFT":
            raise CoreError(409, "NOT_PATCHABLE", "Only a draft version can be changed")
        if version["content_revision"] != record["content_revision"]:
            raise CoreError(
                409, "CONFLICT", "content changed since the session started; abort and restart"
            )
        start = record["next_index"]
        batch = record["source_row_ids"][start : start + BATCH_SIZE]
        source_ids = [str(value) for value in batch]
        plan = _plan_span(
            _ordered_rows(session, version["id"]),
            source_ids,
            items,
            _spine_codes(session, record["spine_id"]),
            subject=record["subject"],
        )
    after = start + len(batch)
    remaining_after = len(record["source_row_ids"]) - after
    change = _change(OPERATION_COMMIT, record["spine_id"], version["id"], actor, source_ids, plan)
    change.update(
        {
            "session_id": str(session_id),
            "batch_id": str(batch_id),
            "subject": record["subject"],
            "session_revision": record["content_revision"],
            "next_index": start,
            "batch_size": len(batch),
            "next_batch_id": str(uuid.uuid4()) if remaining_after > 0 else None,
            "status_after": "open" if remaining_after > 0 else "completed",
            "remaining_after": remaining_after,
        }
    )
    return _proposal(engine, actor, record["spine_id"], version, change, count=len(plan["written"]))


def apply_span(
    session, change: dict[str, Any], *, proposal_id: uuid.UUID, actor: CoreActor
) -> None:
    """Write an approved span plan inside commit_approved's transaction, under the approver role."""
    session.execute(
        sa.text("SELECT set_config('app.apply_proposal_id', :id, true)"),
        {"id": str(proposal_id)},
    )
    version_id = uuid.UUID(change["version_id"])
    is_commit = change["operation"] == OPERATION_COMMIT
    if is_commit:
        cursor = (
            session.execute(
                sa.text(
                    "SELECT status, next_index, open_batch_id, content_revision "
                    "FROM tenant_unpack_sessions WHERE id = :id"
                ),
                {"id": uuid.UUID(change["session_id"])},
            )
            .mappings()
            .one_or_none()
        )
        if (
            cursor is None
            or cursor["status"] != "open"
            or str(cursor["open_batch_id"] or "") != change["batch_id"]
            or cursor["next_index"] != change["next_index"]
            or cursor["content_revision"] != change["session_revision"]
        ):
            raise governance.GovernanceError(
                "REVISION_CONFLICT", "the unpack session changed since the proposal", 409
            )

    current = [
        str(row_id)
        for (row_id,) in session.execute(
            sa.text("SELECT id FROM spine_rows WHERE spine_version_id = :v ORDER BY row_order"),
            {"v": version_id},
        )
    ]
    if current != change["base_order"]:
        raise governance.GovernanceError("REVISION_CONFLICT", "rows changed since proposal", 409)

    for row_id in change["row_ids"]:
        result = session.execute(
            sa.text(
                "DELETE FROM spine_rows WHERE tenant_id = current_tenant_id() "
                "AND id = :row AND spine_version_id = :version"
            ),
            {"row": uuid.UUID(row_id), "version": version_id},
        )
        if result.rowcount != 1:
            raise governance.GovernanceError("ROW_NOT_FOUND", "row not found in this version", 409)

    for item in change["rows"]:
        if item["new"]:
            continue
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

    new_rows = [item for item in change["rows"] if item["new"]]
    for index, item in enumerate(new_rows, start=1):
        try:
            session.execute(
                sa.text(
                    "INSERT INTO spine_rows (id, tenant_id, spine_version_id, row_order, "
                    f"{rowcols.insert_columns()}) VALUES (:id, :tenant, :version, :order, "
                    f"{rowcols.insert_values()})"
                ),
                {
                    **rowcols.sql_values(item),
                    "id": uuid.UUID(item["id"]),
                    "tenant": actor.tenant_id,
                    "version": version_id,
                    "order": _INSERT_ORDER_BASE - index,
                },
            )
        except IntegrityError as exc:
            raise governance.GovernanceError(
                "CONFLICT", "Course_ID_National already exists in this version", 409
            ) from exc

    # Two steps so the row_order values never collide while they are renumbered.
    final_order = change["final_order"]
    for index, row_id in enumerate(final_order, start=1):
        session.execute(
            sa.text(
                "UPDATE spine_rows SET row_order = :o WHERE id = :id AND spine_version_id = :v"
            ),
            {"o": -(1_000_000 + index), "id": uuid.UUID(row_id), "v": version_id},
        )
    for index, row_id in enumerate(final_order, start=1):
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
    if is_commit:
        new_revision = int(change["session_revision"]) + 1
        remaining_after = int(change["remaining_after"])
        session.execute(
            sa.text(
                "UPDATE tenant_unpack_sessions SET next_index = :next, open_batch_id = :batch, "
                "status = :status, content_revision = :revision WHERE id = :id"
            ),
            {
                "next": change["next_index"] + change["batch_size"],
                "batch": uuid.UUID(change["next_batch_id"]) if change["next_batch_id"] else None,
                "status": change["status_after"],
                "revision": new_revision,
                "id": uuid.UUID(change["session_id"]),
            },
        )
        action = AUDIT_BATCH_COMMITTED
        details: dict[str, Any] = {
            "proposal_id": str(proposal_id),
            "batch_size": change["batch_size"],
            "written_count": len(change["rows"]),
            "deleted_count": len(change["row_ids"]),
            "remaining_source_rows": remaining_after,
        }
    else:
        action = AUDIT_ROWS_REPLACED
        details = {
            "proposal_id": str(proposal_id),
            "source_count": len(change["source_row_ids"]),
            "written_count": len(change["rows"]),
            "deleted_count": len(change["row_ids"]),
        }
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
            "spine": uuid.UUID(change["spine_id"]),
            "version": version_id,
            "details": json.dumps(details),
        },
    )
