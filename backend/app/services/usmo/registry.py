"""USMO registry: import and list operator-supplied USMO entries (tenant-shared).

The application never creates a USMO identifier. Each entry's ``usmo_id`` must come
from the imported file. Re-importing an existing ``usmo_id`` is rejected rather than
silently overwritten, so no approved reference changes without an explicit operator action.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.catalog.parsers import ImportFormatError, parse_records
from app.services.usmo.models import UsmoEntry

_OPTIONAL = ("description", "k12_subject_code")


class UsmoError(ValueError):
    """Business-rule failure. The message is safe to return to the client."""


def import_usmo_entries(
    session: Session, tenant_id: uuid.UUID, user_id: uuid.UUID, fmt: str, text: str
) -> list[UsmoEntry]:
    try:
        records = parse_records(fmt, text, key_field="usmo_id", optional_fields=_OPTIONAL)
    except ImportFormatError as exc:
        raise UsmoError(str(exc)) from exc
    incoming = [r.key for r in records]
    existing = set(
        session.scalars(
            select(UsmoEntry.usmo_id).where(
                UsmoEntry.tenant_id == tenant_id, UsmoEntry.usmo_id.in_(incoming)
            )
        )
    )
    if existing:
        raise UsmoError(f"usmo_id already registered: {sorted(existing)[0]}")
    entries = [
        UsmoEntry(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            usmo_id=r.key,
            title=r.title,
            description=r.extra.get("description", ""),
            k12_subject_code=r.extra.get("k12_subject_code") or None,
            created_by=user_id,
        )
        for r in records
    ]
    session.add_all(entries)
    session.flush()
    return entries


def list_usmo_entries(session: Session, tenant_id: uuid.UUID) -> list[UsmoEntry]:
    return list(
        session.scalars(
            select(UsmoEntry).where(UsmoEntry.tenant_id == tenant_id).order_by(UsmoEntry.usmo_id)
        )
    )
