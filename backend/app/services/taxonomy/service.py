"""Import and read controlled vocabularies. Operator import only; tenant-shared, never global.

No node is created by the application. A duplicate code within one type is rejected,
never overwritten.
"""

from __future__ import annotations

import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.catalog.parsers import ImportFormatError, parse_records
from app.services.taxonomy.models import TaxonomyNode

_TYPE = re.compile(r"^[A-Z][A-Z0-9_]{0,59}$")
_INACTIVE = frozenset({"false", "0", "no", "n"})


class TaxonomyError(ValueError):
    """Business-rule failure. The message is safe to return to the client."""


def import_taxonomy_nodes(
    session: Session, tenant_id: uuid.UUID, taxonomy_type: str, fmt: str, text: str
) -> list[TaxonomyNode]:
    if not _TYPE.fullmatch(taxonomy_type):
        raise TaxonomyError("taxonomy_type must be upper-case letters, digits or underscore")
    try:
        records = parse_records(
            fmt, text, key_field="code", title_field="name", optional_fields=("is_active",)
        )
    except ImportFormatError as exc:
        raise TaxonomyError(str(exc)) from exc
    existing = set(
        session.scalars(
            select(TaxonomyNode.code).where(
                TaxonomyNode.tenant_id == tenant_id,
                TaxonomyNode.taxonomy_type == taxonomy_type,
                TaxonomyNode.code.in_([r.key for r in records]),
            )
        )
    )
    if existing:
        raise TaxonomyError(f"taxonomy code already registered: {sorted(existing)[0]}")
    nodes = [
        TaxonomyNode(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            taxonomy_type=taxonomy_type,
            code=r.key,
            name=r.title,
            is_active=r.extra.get("is_active", "").lower() not in _INACTIVE,
        )
        for r in records
    ]
    session.add_all(nodes)
    session.flush()
    return nodes


def active_names(session: Session, tenant_id: uuid.UUID, taxonomy_type: str) -> dict[str, str]:
    """Active code -> name for one vocabulary, read in the caller's tenant."""
    rows = session.execute(
        select(TaxonomyNode.code, TaxonomyNode.name).where(
            TaxonomyNode.tenant_id == tenant_id,
            TaxonomyNode.taxonomy_type == taxonomy_type,
            TaxonomyNode.is_active.is_(True),
        )
    ).all()
    return {code: name for code, name in rows}
