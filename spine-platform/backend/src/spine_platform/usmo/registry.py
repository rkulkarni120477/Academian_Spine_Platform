"""USMO registry: ADMIN import of entries and reading by any registry reader.

The application never creates a USMO identifier: each usmo_id comes from the imported file.
A usmo_id that is already registered is refused, never overwritten. Entries are immutable.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.spines.core import CoreActor, CoreError
from spine_platform.usmo.parsers import ImportFormatError, parse_records

READER_ROLES = frozenset({"CREATOR", "SME_REVIEWER", "ADMIN"})
_OPTIONAL = ("description", "k12_subject_code")
_COLUMNS = "id, usmo_id, title, description, k12_subject_code, created_by, created_at"


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def import_entries(engine: Engine, actor: CoreActor, fmt: str, text: str) -> list[dict[str, Any]]:
    if "ADMIN" not in actor.roles:
        raise CoreError(403, "FORBIDDEN", "forbidden")
    try:
        records = parse_records(fmt, text, key_field="usmo_id", optional_fields=_OPTIONAL)
    except ImportFormatError as exc:
        raise CoreError(422, "INVALID_INPUT", str(exc)) from exc
    incoming = [r.key for r in records]
    with _session(engine, actor) as session, session.begin():
        existing = set(
            session.execute(
                sa.text("SELECT usmo_id FROM usmo_entries WHERE usmo_id = ANY(:ids)"),
                {"ids": incoming},
            ).scalars()
        )
        if existing:
            raise CoreError(
                422, "INVALID_INPUT", f"usmo_id already registered: {sorted(existing)[0]}"
            )
        created: list[dict[str, Any]] = []
        batch_id = uuid.uuid4()
        for record in records:
            entry_id = uuid.uuid4()
            session.execute(
                sa.text(
                    "INSERT INTO usmo_entries (id, tenant_id, usmo_id, title, description, "
                    "k12_subject_code, created_by) VALUES (:id, :tenant, :usmo, :title, "
                    ":description, :subject, :user)"
                ),
                {
                    "id": entry_id,
                    "tenant": actor.tenant_id,
                    "usmo": record.key,
                    "title": record.title,
                    "description": record.extra.get("description", ""),
                    "subject": record.extra.get("k12_subject_code") or None,
                    "user": actor.user_id,
                },
            )
            created.append({"id": str(entry_id), "usmo_id": record.key})
        session.execute(
            sa.text(
                "INSERT INTO audit_events (id, tenant_id, actor_id, action, entity_type, "
                "entity_id, details) VALUES (:id, :tenant, :actor, 'usmo_import', "
                "'usmo_entry', :entity, CAST(:details AS jsonb))"
            ),
            {
                "id": uuid.uuid4(),
                "tenant": actor.tenant_id,
                "actor": actor.user_id,
                "entity": str(batch_id),
                "details": json.dumps({"detail": f"{len(created)} entries imported"}),
            },
        )
    return created


def list_entries(engine: Engine, actor: CoreActor) -> list[dict[str, Any]]:
    if not actor.roles.intersection(READER_ROLES):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    with _session(engine, actor) as session, session.begin():
        rows = session.execute(
            sa.text(f"SELECT {_COLUMNS} FROM usmo_entries ORDER BY usmo_id")
        ).mappings()
        return [dict(row) for row in rows]


__all__ = ["import_entries", "list_entries"]
