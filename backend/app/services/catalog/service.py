"""Catalog versions: import as DRAFT, then an explicit operator activation to ACTIVE.

Only ACTIVE versions participate in legacy backfill matching. Items are stored exactly
as the operator's file provides them; no external_id or URI is generated.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.catalog.parsers import ImportFormatError, parse_records
from app.services.usmo.models import CatalogItem, CatalogVersion

_KEY = re.compile(r"^[a-z0-9][a-z0-9._-]{0,118}[a-z0-9]$")


class CatalogError(ValueError):
    """Business-rule failure. The message is safe to return to the client."""


class CatalogNotFound(CatalogError):
    pass


def import_catalog_version(
    session: Session,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    catalog_key: str,
    version_label: str,
    fmt: str,
    text: str,
) -> CatalogVersion:
    if not _KEY.fullmatch(catalog_key):
        raise CatalogError("catalog_key must be lowercase letters, digits, dot, dash or underscore")
    label = version_label.strip()
    if not label or len(label) > 120:
        raise CatalogError("version_label is required and must be at most 120 characters")
    try:
        records = parse_records(fmt, text, key_field="external_id", optional_fields=("uri",))
    except ImportFormatError as exc:
        raise CatalogError(str(exc)) from exc

    taken = session.scalar(
        select(CatalogVersion.id).where(
            CatalogVersion.tenant_id == tenant_id,
            CatalogVersion.catalog_key == catalog_key,
            CatalogVersion.version_label == label,
        )
    )
    if taken is not None:
        raise CatalogError("this catalog version label already exists")

    version = CatalogVersion(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        catalog_key=catalog_key,
        version_label=label,
        status="DRAFT",
        created_by=user_id,
    )
    session.add(version)
    session.flush()
    session.add_all(
        CatalogItem(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            catalog_version_id=version.id,
            external_id=r.key,
            title=r.title,
            uri=r.extra.get("uri") or None,
        )
        for r in records
    )
    session.flush()
    return version


def activate_catalog_version(
    session: Session, tenant_id: uuid.UUID, version_id: uuid.UUID
) -> CatalogVersion:
    version = session.scalar(
        select(CatalogVersion).where(
            CatalogVersion.id == version_id, CatalogVersion.tenant_id == tenant_id
        )
    )
    if version is None:
        raise CatalogNotFound("catalog version not found")
    if version.status != "DRAFT":
        raise CatalogError("only a DRAFT catalog version can be activated")
    version.status = "ACTIVE"
    version.activated_at = datetime.now(UTC)
    session.flush()
    return version


def list_catalog_versions(session: Session, tenant_id: uuid.UUID) -> list[CatalogVersion]:
    return list(
        session.scalars(
            select(CatalogVersion)
            .where(CatalogVersion.tenant_id == tenant_id)
            .order_by(CatalogVersion.catalog_key, CatalogVersion.created_at)
        )
    )
