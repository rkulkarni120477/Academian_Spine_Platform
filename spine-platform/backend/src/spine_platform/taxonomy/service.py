"""Controlled-vocabulary nodes: ADMIN import, reads by registry readers.

Codes and names come from the operator's file. The application never mints a code. A duplicate
code within one type is refused, never overwritten. Nodes are immutable.
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.spines.core import CoreActor, CoreError
from spine_platform.usmo.parsers import ImportFormatError, parse_records

READER_ROLES = frozenset({"CREATOR", "SME_REVIEWER", "ADMIN"})
K12_SUBJECT = "K12_SUBJECT"
_TYPE = re.compile(r"^[A-Z][A-Z0-9_]{0,59}$")
_INACTIVE = frozenset({"false", "0", "no", "n"})
_COLUMNS = "id, taxonomy_type, code, name, is_active, created_at"


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def import_nodes(
    engine: Engine, actor: CoreActor, taxonomy_type: str, fmt: str, text: str
) -> list[dict[str, Any]]:
    if "ADMIN" not in actor.roles:
        raise CoreError(403, "FORBIDDEN", "forbidden")
    if not _TYPE.fullmatch(taxonomy_type):
        raise CoreError(
            422, "INVALID_INPUT", "taxonomy_type must be upper-case letters, digits or underscore"
        )
    try:
        records = parse_records(
            fmt, text, key_field="code", title_field="name", optional_fields=("is_active",)
        )
    except ImportFormatError as exc:
        raise CoreError(422, "INVALID_INPUT", str(exc)) from exc
    batch_id = uuid.uuid4()
    with _session(engine, actor) as session, session.begin():
        existing = set(
            session.execute(
                sa.text(
                    "SELECT code FROM tenant_taxonomy_nodes "
                    "WHERE taxonomy_type = :type AND code = ANY(:codes)"
                ),
                {"type": taxonomy_type, "codes": [r.key for r in records]},
            ).scalars()
        )
        if existing:
            raise CoreError(
                422, "INVALID_INPUT", f"taxonomy code already registered: {sorted(existing)[0]}"
            )
        for record in records:
            session.execute(
                sa.text(
                    "INSERT INTO tenant_taxonomy_nodes (id, tenant_id, taxonomy_type, code, name, "
                    "is_active, created_by) VALUES (:id, :tenant, :type, :code, :name, :active, "
                    ":user)"
                ),
                {
                    "id": uuid.uuid4(),
                    "tenant": actor.tenant_id,
                    "type": taxonomy_type,
                    "code": record.key,
                    "name": record.title,
                    "active": record.extra.get("is_active", "").lower() not in _INACTIVE,
                    "user": actor.user_id,
                },
            )
        session.execute(
            sa.text(
                "INSERT INTO audit_events (id, tenant_id, actor_id, action, entity_type, "
                "entity_id, details) VALUES (:id, :tenant, :actor, 'taxonomy_import', "
                "'taxonomy', :entity, CAST(:details AS jsonb))"
            ),
            {
                "id": uuid.uuid4(),
                "tenant": actor.tenant_id,
                "actor": actor.user_id,
                "entity": str(batch_id),
                "details": json.dumps({"detail": f"{len(records)} {taxonomy_type} nodes imported"}),
            },
        )
        rows = session.execute(
            sa.text(
                f"SELECT {_COLUMNS} FROM tenant_taxonomy_nodes "
                "WHERE taxonomy_type = :type AND code = ANY(:codes) ORDER BY code"
            ),
            {"type": taxonomy_type, "codes": [r.key for r in records]},
        ).mappings()
        return [dict(row) for row in rows]


def list_nodes(
    engine: Engine, actor: CoreActor, taxonomy_type: str | None = None
) -> list[dict[str, Any]]:
    if not actor.roles.intersection(READER_ROLES):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    with _session(engine, actor) as session, session.begin():
        if taxonomy_type is None:
            rows = session.execute(
                sa.text(
                    f"SELECT {_COLUMNS} FROM tenant_taxonomy_nodes ORDER BY taxonomy_type, code"
                )
            ).mappings()
        else:
            rows = session.execute(
                sa.text(
                    f"SELECT {_COLUMNS} FROM tenant_taxonomy_nodes "
                    "WHERE taxonomy_type = :type ORDER BY code"
                ),
                {"type": taxonomy_type},
            ).mappings()
        return [dict(row) for row in rows]


def active_names(session: Any, taxonomy_type: str) -> dict[str, str]:
    """Active code to name for one vocabulary, read inside the caller's tenant session."""
    rows = session.execute(
        sa.text(
            "SELECT code, name FROM tenant_taxonomy_nodes WHERE taxonomy_type = :type AND is_active"
        ),
        {"type": taxonomy_type},
    ).all()
    return {code: name for code, name in rows}


__all__ = ["K12_SUBJECT", "active_names", "import_nodes", "list_nodes"]
