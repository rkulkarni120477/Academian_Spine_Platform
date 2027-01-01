"""Catalogue versions: ADMIN import as DRAFT, then one ADMIN activation to ACTIVE.

Items are stored exactly as the operator's file gives them. No external_id or URI is generated.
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
_KEY = re.compile(r"^[a-z0-9][a-z0-9._-]{0,118}[a-z0-9]$")
_VERSION_COLUMNS = "id, catalog_key, version_label, status, created_by, created_at, activated_at"


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def _require_admin(actor: CoreActor) -> None:
    if "ADMIN" not in actor.roles:
        raise CoreError(403, "FORBIDDEN", "forbidden")


def import_version(
    engine: Engine,
    actor: CoreActor,
    catalog_key: str,
    version_label: str,
    fmt: str,
    text: str,
) -> dict[str, Any]:
    _require_admin(actor)
    if not _KEY.fullmatch(catalog_key):
        raise CoreError(
            422,
            "INVALID_INPUT",
            "catalog_key must be lowercase letters, digits, dot, dash or underscore",
        )
    label = version_label.strip()
    if not label or len(label) > 120:
        raise CoreError(
            422, "INVALID_INPUT", "version_label is required and must be at most 120 characters"
        )
    try:
        records = parse_records(fmt, text, key_field="external_id", optional_fields=("uri",))
    except ImportFormatError as exc:
        raise CoreError(422, "INVALID_INPUT", str(exc)) from exc

    version_id = uuid.uuid4()
    with _session(engine, actor) as session, session.begin():
        taken = session.execute(
            sa.text(
                "SELECT 1 FROM tenant_catalog_versions "
                "WHERE catalog_key = :key AND version_label = :label"
            ),
            {"key": catalog_key, "label": label},
        ).scalar()
        if taken is not None:
            raise CoreError(422, "INVALID_INPUT", "this catalog version label already exists")
        session.execute(
            sa.text(
                "INSERT INTO tenant_catalog_versions (id, tenant_id, catalog_key, version_label, "
                "status, "
                "created_by) VALUES (:id, :tenant, :key, :label, 'DRAFT', :user)"
            ),
            {
                "id": version_id,
                "tenant": actor.tenant_id,
                "key": catalog_key,
                "label": label,
                "user": actor.user_id,
            },
        )
        for record in records:
            session.execute(
                sa.text(
                    "INSERT INTO tenant_catalog_items (id, tenant_id, catalog_version_id, "
                    "external_id, "
                    "title, uri) VALUES (:id, :tenant, :version, :external, :title, :uri)"
                ),
                {
                    "id": uuid.uuid4(),
                    "tenant": actor.tenant_id,
                    "version": version_id,
                    "external": record.key,
                    "title": record.title,
                    "uri": record.extra.get("uri") or None,
                },
            )
        session.execute(
            sa.text(
                "INSERT INTO audit_events (id, tenant_id, actor_id, action, entity_type, "
                "entity_id, details) VALUES (:id, :tenant, :actor, 'catalog_import', "
                "'catalog_version', :entity, CAST(:details AS jsonb))"
            ),
            {
                "id": uuid.uuid4(),
                "tenant": actor.tenant_id,
                "actor": actor.user_id,
                "entity": str(version_id),
                "details": json.dumps({"detail": f"{len(records)} items imported"}),
            },
        )
        row = (
            session.execute(
                sa.text(f"SELECT {_VERSION_COLUMNS} FROM tenant_catalog_versions WHERE id = :id"),
                {"id": version_id},
            )
            .mappings()
            .one()
        )
    return dict(row)


def activate_version(engine: Engine, actor: CoreActor, version_id: uuid.UUID) -> dict[str, Any]:
    _require_admin(actor)
    with _session(engine, actor) as session, session.begin():
        current = session.execute(
            sa.text(
                "SELECT status FROM tenant_catalog_versions WHERE id = :id AND tenant_id = :tenant"
            ),
            {"id": version_id, "tenant": actor.tenant_id},
        ).scalar()
        if current is None:
            raise CoreError(404, "NOT_FOUND", "catalog version not found")
        if current != "DRAFT":
            raise CoreError(422, "INVALID_INPUT", "only a DRAFT catalog version can be activated")
        session.execute(
            sa.text(
                "UPDATE tenant_catalog_versions SET status = 'ACTIVE' "
                "WHERE id = :id AND tenant_id = :tenant"
            ),
            {"id": version_id, "tenant": actor.tenant_id},
        )
        row = (
            session.execute(
                sa.text(f"SELECT {_VERSION_COLUMNS} FROM tenant_catalog_versions WHERE id = :id"),
                {"id": version_id},
            )
            .mappings()
            .one()
        )
    return dict(row)


def list_versions(engine: Engine, actor: CoreActor) -> list[dict[str, Any]]:
    if not actor.roles.intersection(READER_ROLES):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    with _session(engine, actor) as session, session.begin():
        rows = session.execute(
            sa.text(
                f"SELECT {_VERSION_COLUMNS} FROM tenant_catalog_versions "
                "ORDER BY catalog_key, created_at"
            )
        ).mappings()
        return [dict(row) for row in rows]


__all__ = ["activate_version", "import_version", "list_versions"]
