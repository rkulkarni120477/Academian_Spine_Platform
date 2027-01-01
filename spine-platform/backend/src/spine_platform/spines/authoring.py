"""Spine authoring writes: rows, clone, validation and audit (Phase E, route port slice 5).

Rules follow the reference app/services/spine/authoring.py:
- Only an ADMIN, or the CREATOR who owns the spine, writes.
- A version is editable only in DRAFT, GENERATED or CHANGES_REQUESTED. The database also freezes
  rows of APPROVED and PUBLISHED versions (migration 0002 trigger).
- A row write must present the version's content_revision it read. A stale token is a conflict.
- Clone copies rows into a new DRAFT and never changes the source.

Known differences, recorded in DECISIONS-LOG.md:
- The revision token is spine_versions.content_revision (target rows have no revision). Every row
  write increments it.
- Row fields are the 14 national columns. The reference accepts all 233 CRE columns.
- spine_versions has no parent column, so a clone does not record its source version.
"""

from __future__ import annotations

import json
import uuid

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.export.national import NATIONAL_FIELDS, NATIONAL_HEADER
from spine_platform.spines.core import CoreActor, CoreError
from spine_platform.spines.validation import (
    COURSE_LEVELS,
    VALID_ASSESSMENT,
    VALID_BLOOMS,
    mechanical_check,
)

EDITABLE = ("DRAFT", "GENERATED", "CHANGES_REQUESTED")
MAX_FIELD_CHARS = 4000
MAX_HOURS = 1000
HEADER_TO_FIELD = dict(zip(NATIONAL_HEADER, NATIONAL_FIELDS, strict=True))
ENUMERATED = {
    "course_level": COURSE_LEVELS,
    "blooms_level": VALID_BLOOMS,
    "assessment_method": VALID_ASSESSMENT,
}
# Content columns copied by clone: everything a row carries, except identity and enrichment state.
CLONE_COLUMNS = (
    *NATIONAL_FIELDS,
    "k12_fields",
    "usmo_objectives",
    "advance_cte_data",
    "state_standards_data",
    "certificate_data",
    "certificates",
)


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def _invalid(message: str) -> CoreError:
    return CoreError(422, "INVALID_INPUT", message)


def validate_fields(fields: dict[str, str]) -> dict[str, str]:
    """Translate CSV-header keys to columns and validate each value (reference contract rules)."""
    values: dict[str, str] = {}
    for header, raw in fields.items():
        name = HEADER_TO_FIELD.get(header)
        if name is None:
            raise _invalid(f"unknown column '{header}'")
        if not isinstance(raw, str):
            raise _invalid(f"{header} must be text")
        if len(raw) > MAX_FIELD_CHARS:
            raise _invalid(f"{header} exceeds {MAX_FIELD_CHARS} characters")
        text = raw.strip()
        if name in ENUMERATED and text and text not in ENUMERATED[name]:
            raise _invalid(f"{header} has an invalid value")
        if (
            name == "suggested_instr_hours"
            and text
            and (not text.isdigit() or int(text) > MAX_HOURS)
        ):
            raise _invalid(f"Suggested_Instr_Hours must be a whole number from 0 to {MAX_HOURS}")
        values[name] = text
    return values


def _version_for_write(session, actor: CoreActor, spine_id: uuid.UUID, version_id: uuid.UUID):
    if not actor.roles.intersection({"CREATOR", "ADMIN"}):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    spine = session.execute(
        sa.text("SELECT created_by FROM spines WHERE id = :id FOR UPDATE"),
        {"id": spine_id},
    ).one_or_none()
    if spine is None:
        raise CoreError(404, "NOT_FOUND", "not found")
    if "CREATOR" in actor.roles and spine.created_by != actor.user_id:
        raise CoreError(403, "FORBIDDEN", "forbidden")
    version = (
        session.execute(
            sa.text(
                "SELECT id, status::text AS status, content_revision FROM spine_versions "
                "WHERE id = :v AND spine_id = :s FOR UPDATE"
            ),
            {"v": version_id, "s": spine_id},
        )
        .mappings()
        .one_or_none()
    )
    if version is None:
        raise CoreError(404, "NOT_FOUND", "not found")
    if version["status"] not in EDITABLE:
        raise CoreError(409, "CONFLICT", "version is not editable in its current status")
    return version


def _bump(session, version_id: uuid.UUID) -> None:
    session.execute(
        sa.text("UPDATE spine_versions SET content_revision = content_revision + 1 WHERE id = :v"),
        {"v": version_id},
    )


def _audit(session, actor: CoreActor, action: str, spine_id, version_id, detail: str) -> None:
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


def _ensure_unique_course(session, version_id, course_id: str, except_row=None) -> None:
    params = {"v": version_id, "c": course_id, "r": except_row or uuid.UUID(int=0)}
    clash = session.execute(
        sa.text(
            "SELECT 1 FROM spine_rows WHERE spine_version_id = :v "
            "AND course_id_national = :c AND id <> :r"
        ),
        params,
    ).first()
    if clash is not None:
        raise CoreError(409, "CONFLICT", "Course_ID_National already exists in this version")


def _row_view(row) -> dict:
    return {
        "id": str(row["id"]),
        "position": row["row_order"],
        "fields": {header: str(row[field]) for header, field in HEADER_TO_FIELD.items()},
    }


def add_row(
    engine: Engine,
    actor: CoreActor,
    spine_id: uuid.UUID,
    version_id: uuid.UUID,
    fields: dict[str, str],
) -> dict:
    values = validate_fields(fields)
    if not values.get("course_id_national"):
        raise _invalid("Course_ID_National is required")
    row_id = uuid.uuid4()
    with _session(engine, actor) as session, session.begin():
        version = _version_for_write(session, actor, spine_id, version_id)
        _ensure_unique_course(session, version_id, values["course_id_national"])
        position = session.execute(
            sa.text(
                "SELECT COALESCE(MAX(row_order), 0) + 1 FROM spine_rows WHERE spine_version_id = :v"
            ),
            {"v": version_id},
        ).scalar_one()
        columns = ", ".join(NATIONAL_FIELDS)
        names = ", ".join(f":{name}" for name in NATIONAL_FIELDS)
        params = {name: values.get(name, "") for name in NATIONAL_FIELDS}
        params["suggested_instr_hours"] = int(values.get("suggested_instr_hours") or 0)
        try:
            session.execute(
                sa.text(
                    f"INSERT INTO spine_rows (id, tenant_id, spine_version_id, row_order, "
                    f"certificates, {columns}) VALUES (:id, :tenant, :v, :pos, '[]', {names})"
                ),
                {
                    "id": row_id,
                    "tenant": actor.tenant_id,
                    "v": version_id,
                    "pos": position,
                    **params,
                },
            )
        except sa.exc.IntegrityError as exc:
            raise CoreError(
                409, "CONFLICT", "Course_ID_National already exists in this version"
            ) from exc
        _bump(session, version_id)
        _audit(session, actor, "ROW_ADDED", spine_id, version_id, f"row {row_id} added")
        row = (
            session.execute(
                sa.text(f"SELECT id, row_order, {columns} FROM spine_rows WHERE id = :id"),
                {"id": row_id},
            )
            .mappings()
            .one()
        )
    return {**_row_view(row), "content_revision": version["content_revision"] + 1}


def update_row(
    engine: Engine,
    actor: CoreActor,
    spine_id: uuid.UUID,
    version_id: uuid.UUID,
    row_id: uuid.UUID,
    expected_revision: int,
    fields: dict[str, str],
) -> dict:
    values = validate_fields(fields)
    if "course_id_national" in values and not values["course_id_national"]:
        raise _invalid("Course_ID_National cannot be empty")
    with _session(engine, actor) as session, session.begin():
        version = _version_for_write(session, actor, spine_id, version_id)
        if version["content_revision"] != expected_revision:
            raise CoreError(409, "CONFLICT", "row changed since it was read; reload and retry")
        exists = session.execute(
            sa.text("SELECT 1 FROM spine_rows WHERE id = :id AND spine_version_id = :v"),
            {"id": row_id, "v": version_id},
        ).first()
        if exists is None:
            raise CoreError(404, "NOT_FOUND", "not found")
        if "course_id_national" in values:
            _ensure_unique_course(session, version_id, values["course_id_national"], row_id)
        if values:
            assignments = ", ".join(f"{name} = :{name}" for name in values)
            params = dict(values)
            if "suggested_instr_hours" in params:
                params["suggested_instr_hours"] = int(params["suggested_instr_hours"] or 0)
            try:
                session.execute(
                    sa.text(f"UPDATE spine_rows SET {assignments} WHERE id = :id"),
                    {**params, "id": row_id},
                )
            except sa.exc.IntegrityError as exc:
                raise CoreError(
                    409, "CONFLICT", "Course_ID_National already exists in this version"
                ) from exc
        _bump(session, version_id)
        _audit(session, actor, "ROW_UPDATED", spine_id, version_id, f"row {row_id} updated")
        columns = ", ".join(NATIONAL_FIELDS)
        row = (
            session.execute(
                sa.text(f"SELECT id, row_order, {columns} FROM spine_rows WHERE id = :id"),
                {"id": row_id},
            )
            .mappings()
            .one()
        )
    return {**_row_view(row), "content_revision": version["content_revision"] + 1}


def clone_version(
    engine: Engine, actor: CoreActor, spine_id: uuid.UUID, source_id: uuid.UUID
) -> dict:
    if not actor.roles.intersection({"CREATOR", "ADMIN"}):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    new_id = uuid.uuid4()
    with _session(engine, actor) as session, session.begin():
        spine = session.execute(
            sa.text("SELECT created_by FROM spines WHERE id = :id FOR UPDATE"), {"id": spine_id}
        ).one_or_none()
        if spine is None:
            raise CoreError(404, "NOT_FOUND", "not found")
        if "CREATOR" in actor.roles and spine.created_by != actor.user_id:
            raise CoreError(403, "FORBIDDEN", "forbidden")
        source = session.execute(
            sa.text("SELECT id FROM spine_versions WHERE id = :v AND spine_id = :s"),
            {"v": source_id, "s": spine_id},
        ).one_or_none()
        if source is None:
            raise CoreError(404, "NOT_FOUND", "not found")
        number = session.execute(
            sa.text(
                "SELECT COALESCE(MAX(version_number), 0) + 1 "
                "FROM spine_versions WHERE spine_id = :s"
            ),
            {"s": spine_id},
        ).scalar_one()
        session.execute(
            sa.text(
                "INSERT INTO spine_versions (id, tenant_id, spine_id, version_number, status, "
                "created_by, change_summary) "
                "VALUES (:id, :tenant, :s, :n, 'DRAFT', :user, :summary)"
            ),
            {
                "id": new_id,
                "tenant": actor.tenant_id,
                "s": spine_id,
                "n": number,
                "user": actor.user_id,
                "summary": f"Cloned from version {source_id}",
            },
        )
        columns = ", ".join(CLONE_COLUMNS)
        session.execute(
            sa.text(
                f"INSERT INTO spine_rows (id, tenant_id, spine_version_id, row_order, {columns}) "
                f"SELECT gen_random_uuid(), tenant_id, :new, row_order, {columns} "
                "FROM spine_rows WHERE spine_version_id = :src"
            ),
            {"new": new_id, "src": source_id},
        )
        _audit(session, actor, "VERSION_CLONED", spine_id, new_id, f"cloned from {source_id}")
        created = (
            session.execute(
                sa.text(
                    "SELECT id, spine_id, version_number, status::text AS status, content_revision "
                    "FROM spine_versions WHERE id = :id"
                ),
                {"id": new_id},
            )
            .mappings()
            .one()
        )
    return dict(created)


def validate(engine: Engine, actor: CoreActor, spine_id: uuid.UUID, version_id: uuid.UUID) -> dict:
    if not actor.roles.intersection({"CREATOR", "SME_REVIEWER", "ADMIN"}):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    columns = ", ".join(NATIONAL_FIELDS)
    with _session(engine, actor) as session, session.begin():
        version = session.execute(
            sa.text(
                "SELECT v.id FROM spine_versions v JOIN spines s ON s.id = v.spine_id "
                "WHERE v.id = :v AND s.id = :s"
            ),
            {"v": version_id, "s": spine_id},
        ).one_or_none()
        if version is None:
            raise CoreError(404, "NOT_FOUND", "not found")
        rows = [
            dict(row)
            for row in session.execute(
                sa.text(
                    f"SELECT {columns} FROM spine_rows "
                    "WHERE spine_version_id = :v ORDER BY row_order"
                ),
                {"v": version_id},
            ).mappings()
        ]
    report = mechanical_check(rows)
    return {
        "row_count": report.row_count,
        "total_hours": report.total_hours,
        "simulation_lab_count": report.simulation_lab_count,
        "warnings": report.warnings,
        "passed": report.passed,
    }


def list_audit(
    engine: Engine, actor: CoreActor, spine_id: uuid.UUID, version_id: uuid.UUID
) -> list[dict]:
    if not actor.roles.intersection({"CREATOR", "ADMIN"}):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    with _session(engine, actor) as session, session.begin():
        rows = session.execute(
            sa.text(
                "SELECT a.action, a.details, a.created_at, a.actor_id "
                "FROM audit_events a WHERE a.entity_id = :v AND a.spine_id = :s "
                "ORDER BY a.created_at, a.action"
            ),
            {"v": str(version_id), "s": spine_id},
        ).mappings()
        return [
            {
                "action": row["action"],
                "actor_id": str(row["actor_id"]) if row["actor_id"] else None,
                "detail": (row["details"] or {}).get("detail", ""),
                "created_at": row["created_at"].isoformat(),
            }
            for row in rows
        ]


__all__ = ["add_row", "update_row", "clone_version", "validate", "list_audit", "validate_fields"]
