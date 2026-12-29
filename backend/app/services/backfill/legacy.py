"""Legacy backfill (P9), scoped exactly as docs/phase-1-decisions.md (third round).

Input: legacy rows in each spine's current version, only when that version is editable
and non-empty. Matching: exact equality of Exam_Objective_ID or Foundation_Standard_Ref
against catalog_items.external_id on ACTIVE catalog versions the operator selected.
Output: PROPOSED concepts and alignments with origin LEGACY_BACKFILL.

Excluded: model calls, USMO resolution, approval, publication, and any invented ID or URI.
APPROVED and PUBLISHED versions are never read for writes. Each run is one tenant.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import SpineRow, SpineVersion, VersionStatus
from app.services.usmo.models import Alignment, CatalogItem, CatalogVersion, Concept

ORIGIN = "LEGACY_BACKFILL"
EDITABLE_STATUSES = frozenset(
    {VersionStatus.DRAFT, VersionStatus.GENERATED, VersionStatus.CHANGES_REQUESTED}
)
# Legacy column -> alignment type. Fixed mapping, not derived from input.
MATCH_FIELDS: Mapping[str, str] = {
    "exam_objective_id": "EXAM_OBJECTIVE",
    "foundation_standard_ref": "FOUNDATION_STANDARD",
}


class BackfillError(ValueError):
    pass


@dataclass
class BackfillResult:
    versions_scanned: int = 0
    rows_scanned: int = 0
    rows_matched: int = 0
    rows_unmatched: int = 0
    concepts_created: int = 0
    alignments_created: int = 0
    skipped_existing: int = 0
    notes: list[str] = field(default_factory=list)


def match_row(
    values: Mapping[str, str], index: Mapping[str, Sequence[uuid.UUID]]
) -> list[tuple[str, str, uuid.UUID]]:
    """Return (legacy_field, alignment_type, catalog_item_id) for each exact hit.

    No trimming, case folding, or fuzzy comparison: equality only, as the spec requires.
    """
    hits: list[tuple[str, str, uuid.UUID]] = []
    for legacy_field, alignment_type in MATCH_FIELDS.items():
        value = values.get(legacy_field, "")
        if not value:
            continue
        for item_id in index.get(value, ()):
            hits.append((legacy_field, alignment_type, item_id))
    return hits


def _active_index(
    session: Session, tenant_id: uuid.UUID, catalog_version_ids: Sequence[uuid.UUID]
) -> dict[str, list[uuid.UUID]]:
    rows = session.execute(
        select(CatalogItem.external_id, CatalogItem.id)
        .join(CatalogVersion, CatalogVersion.id == CatalogItem.catalog_version_id)
        .where(
            CatalogItem.tenant_id == tenant_id,
            CatalogVersion.tenant_id == tenant_id,
            CatalogVersion.status == "ACTIVE",
            CatalogVersion.id.in_(catalog_version_ids),
        )
    ).all()
    index: dict[str, list[uuid.UUID]] = {}
    for external_id, item_id in rows:
        index.setdefault(external_id, []).append(item_id)
    return index


def _current_versions(session: Session, tenant_id: uuid.UUID) -> list[SpineVersion]:
    latest = (
        select(SpineVersion.spine_id, func.max(SpineVersion.version_number).label("max_no"))
        .where(SpineVersion.tenant_id == tenant_id)
        .group_by(SpineVersion.spine_id)
        .subquery()
    )
    return list(
        session.scalars(
            select(SpineVersion)
            .join(
                latest,
                (SpineVersion.spine_id == latest.c.spine_id)
                & (SpineVersion.version_number == latest.c.max_no),
            )
            .where(SpineVersion.tenant_id == tenant_id)
        )
    )


def run_backfill(
    session: Session,
    tenant_id: uuid.UUID,
    catalog_version_ids: Sequence[uuid.UUID],
) -> BackfillResult:
    """Create PROPOSED LEGACY_BACKFILL concepts and alignments for one tenant.

    Idempotent: a row that already has a LEGACY_BACKFILL concept, or an alignment
    triple that already exists, is counted as skipped and not duplicated.
    """
    if not catalog_version_ids:
        raise BackfillError("select at least one ACTIVE catalog version")
    selected = set(
        session.scalars(
            select(CatalogVersion.id).where(
                CatalogVersion.tenant_id == tenant_id,
                CatalogVersion.id.in_(list(catalog_version_ids)),
                CatalogVersion.status == "ACTIVE",
            )
        )
    )
    if selected != set(catalog_version_ids):
        raise BackfillError("every selected catalog version must exist and be ACTIVE")

    index = _active_index(session, tenant_id, list(selected))
    result = BackfillResult()

    for version in _current_versions(session, tenant_id):
        if version.status not in EDITABLE_STATUSES:
            continue
        rows = list(
            session.scalars(
                select(SpineRow)
                .where(SpineRow.tenant_id == tenant_id, SpineRow.version_id == version.id)
                .order_by(SpineRow.position)
            )
        )
        if not rows:
            continue
        result.versions_scanned += 1
        for row in rows:
            result.rows_scanned += 1
            values = {
                "exam_objective_id": row.exam_objective_id.strip(),
                "foundation_standard_ref": row.foundation_standard_ref.strip(),
            }
            hits = match_row(values, index)
            if not hits:
                result.rows_unmatched += 1
                continue
            result.rows_matched += 1
            concept = session.scalar(
                select(Concept).where(Concept.spine_row_id == row.id, Concept.origin == ORIGIN)
            )
            if concept is None:
                concept = Concept(
                    id=uuid.uuid4(),
                    tenant_id=tenant_id,
                    spine_row_id=row.id,
                    label=row.national_skill_statement or row.course_id_national,
                    origin=ORIGIN,
                    status="PROPOSED",
                )
                session.add(concept)
                session.flush()
                result.concepts_created += 1
            for legacy_field, alignment_type, item_id in hits:
                exists = session.scalar(
                    select(Alignment.id).where(
                        Alignment.concept_id == concept.id,
                        Alignment.catalog_item_id == item_id,
                        Alignment.alignment_type == alignment_type,
                    )
                )
                if exists is not None:
                    result.skipped_existing += 1
                    continue
                session.add(
                    Alignment(
                        id=uuid.uuid4(),
                        tenant_id=tenant_id,
                        concept_id=concept.id,
                        catalog_item_id=item_id,
                        alignment_type=alignment_type,
                        origin=ORIGIN,
                        status="PROPOSED",
                        rationale=f"legacy field {legacy_field} matched catalog item exactly",
                    )
                )
                result.alignments_created += 1
    session.flush()
    return result
