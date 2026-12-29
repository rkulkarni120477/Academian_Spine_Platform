"""CRE 233-column workbook export: one APPROVED or PUBLISHED version, persisted rows only.

Gate order: reader role, then viewer visibility (viewers see PUBLISHED only; other
versions are reported as not found), then status (APPROVED or PUBLISHED), then the
mechanical check on the stored national rows. The export reads and never writes.
Formula-like cells are neutralised by the builder through ``export/safety.py``.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Spine, SpineRow, SpineVersion, VersionStatus
from app.db.session import set_tenant_context
from app.export.cre.builder import XLSX_MEDIA_TYPE, build_workbook
from app.export.cre.profile import ExportProfile, load_export_profile
from app.export.cre.resolve import (
    AlignmentInput,
    AuthorityEntry,
    ConceptInput,
    ReferenceData,
    resolve_rows,
)
from app.services.identity import Principal
from app.services.spine.authoring import (
    DRAFT_READER_ROLES,
    ConflictError,
    NotFoundError,
    get_version,
    require_reader,
)
from app.services.spine.contract import FIELD_TO_HEADER, mechanical_check
from app.services.taxonomy.models import K12_SUBJECT
from app.services.taxonomy.service import active_names
from app.services.usmo.models import Alignment, CatalogItem, CatalogVersion, Concept, UsmoEntry

CRE_PROFILE_ID: Final[str] = "CRE_USMO"
CRE_PROFILE_VERSION: Final[int] = 1
EXPORTABLE: Final[frozenset[VersionStatus]] = frozenset(
    {VersionStatus.APPROVED, VersionStatus.PUBLISHED}
)


@dataclass(frozen=True)
class CreWorkbook:
    content: bytes
    media_type: str
    filename: str
    row_count: int
    output_sha256: str
    content_sha256: str
    warnings: list[dict[str, Any]]


def load_profile() -> ExportProfile:
    return load_export_profile(CRE_PROFILE_ID, CRE_PROFILE_VERSION)


def _load_concepts(
    db: Session, tenant_id: uuid.UUID, rows: list[SpineRow]
) -> tuple[list[ConceptInput], ReferenceData]:
    """Read persisted concepts, USMO entries, alignments and reference lookups for one version."""
    position = {row.id: row.position for row in rows}
    row_values = {row.id: {n: getattr(row, n) for n in FIELD_TO_HEADER} for row in rows}
    concepts = list(
        db.scalars(
            select(Concept).where(
                Concept.spine_row_id.in_(list(position)), Concept.tenant_id == tenant_id
            )
        ).all()
    )
    concepts = [c for c in concepts if c.spine_row_id in position]
    concepts.sort(key=lambda c: (position[c.spine_row_id or uuid.UUID(int=0)], c.origin, str(c.id)))
    entry_ids = {c.usmo_entry_id for c in concepts if c.usmo_entry_id is not None}
    entries = {
        e.id: e
        for e in db.scalars(
            select(UsmoEntry).where(UsmoEntry.id.in_(entry_ids or [uuid.UUID(int=0)]))
        ).all()
    }
    alignments: dict[uuid.UUID, list[AlignmentInput]] = {}
    for alignment, item, cversion in db.execute(
        select(Alignment, CatalogItem, CatalogVersion)
        .join(CatalogItem, CatalogItem.id == Alignment.catalog_item_id)
        .join(CatalogVersion, CatalogVersion.id == CatalogItem.catalog_version_id)
        .where(Alignment.concept_id.in_([c.id for c in concepts] or [uuid.UUID(int=0)]))
        .order_by(CatalogVersion.catalog_key, CatalogItem.external_id)
    ).all():
        alignments.setdefault(alignment.concept_id, []).append(
            AlignmentInput(
                status=alignment.status,
                catalog_key=cversion.catalog_key,
                catalog_version_status=cversion.status,
                external_id=item.external_id,
                title=item.title,
                uri=item.uri,
            )
        )
    inputs = []
    for concept in concepts:
        entry = entries.get(concept.usmo_entry_id) if concept.usmo_entry_id else None
        inputs.append(
            ConceptInput(
                concept_id=concept.id,
                status=concept.status,
                spine_row=row_values[concept.spine_row_id or uuid.UUID(int=0)],
                usmo=AuthorityEntry(entry.usmo_id, entry.title, entry.k12_subject_code)
                if entry
                else None,
                alignments=tuple(alignments.get(concept.id, ())),
            )
        )
    active_keys = frozenset(
        db.scalars(
            select(CatalogVersion.catalog_key).where(CatalogVersion.status == "ACTIVE")
        ).all()
    )
    reference = ReferenceData(
        subject_names=active_names(db, tenant_id, K12_SUBJECT), active_catalog_keys=active_keys
    )
    return inputs, reference


def build_cre_workbook(
    db: Session, principal: Principal, spine: Spine, version: SpineVersion
) -> CreWorkbook:
    require_reader(principal)
    set_tenant_context(db, principal.tenant.id)
    # Same lookup as every other read; a version outside this spine is not found.
    get_version(db, principal, spine, version.id)
    if (
        principal.membership.role not in DRAFT_READER_ROLES
        and version.status != VersionStatus.PUBLISHED
    ):
        raise NotFoundError("not found")
    if version.status not in EXPORTABLE:
        raise ConflictError("only approved or published versions can be exported")

    stored = db.scalars(
        select(SpineRow).where(SpineRow.version_id == version.id).order_by(SpineRow.position)
    ).all()
    if not stored:
        raise ConflictError("the version has no rows to export")
    dicts = [{name: getattr(row, name) for name in FIELD_TO_HEADER} for row in stored]
    if not mechanical_check(dicts).passed:
        raise ConflictError("mechanical validation must pass before export")

    profile = load_profile()
    concepts, reference = _load_concepts(db, principal.tenant.id, list(stored))
    resolution = resolve_rows(profile, concepts, reference)
    if resolution.blocking:
        # Fixed condition codes only; the messages and values stay out of the response.
        codes = sorted({b["code"] for b in resolution.blocking})
        raise ConflictError(f"CRE export is blocked: {', '.join(codes)}")
    built = build_workbook(profile, resolution.rows)
    return CreWorkbook(
        content=built.content,
        media_type=XLSX_MEDIA_TYPE,
        filename=f"cre-{spine.id}-v{version.version_number}.xlsx",
        row_count=len(resolution.rows),
        output_sha256=built.output_sha256,
        content_sha256=built.content_sha256,
        warnings=resolution.warnings,
    )
