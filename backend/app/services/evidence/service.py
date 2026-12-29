"""Evidence records linking verbatim source excerpts to a Spine.

An excerpt must appear verbatim (whitespace-normalised) in the cited text: the crawl
result when one is given, otherwise the library source content. This keeps provenance
checkable. Evidence never approves, publishes, or edits Spine content.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AuditEvent
from app.db.session import set_tenant_context
from app.services.crawl import service as crawl_service
from app.services.crawl.models import CRAWL_READY, CrawlResult
from app.services.evidence.models import EvidenceRecord
from app.services.identity import Principal
from app.services.sources import library
from app.services.spine import authoring
from app.services.spine.authoring import ForbiddenError, InvalidInputError

MAX_EXCERPT_CHARS = 2000
MAX_LOCATOR_CHARS = 512


def normalize_space(text: str) -> str:
    return " ".join(text.split())


def excerpt_in_text(excerpt: str, text: str) -> bool:
    needle = normalize_space(excerpt)
    return bool(needle) and needle in normalize_space(text)


def add_evidence(
    db: Session,
    principal: Principal,
    spine_id: uuid.UUID,
    *,
    library_source_id: uuid.UUID,
    excerpt: str,
    crawl_result_id: uuid.UUID | None = None,
    locator: str = "",
) -> EvidenceRecord:
    spine = authoring.get_spine(db, principal, spine_id)
    authoring.require_writer(principal, spine)
    source = library.get_library_source(db, principal, library_source_id)

    clean_excerpt = excerpt.strip()
    if not clean_excerpt or len(clean_excerpt) > MAX_EXCERPT_CHARS:
        raise InvalidInputError(f"excerpt must be 1 to {MAX_EXCERPT_CHARS} characters")
    clean_locator = locator.strip()
    if len(clean_locator) > MAX_LOCATOR_CHARS:
        raise InvalidInputError(f"locator exceeds {MAX_LOCATOR_CHARS} characters")

    basis = source.content
    if crawl_result_id is not None:
        crawl: CrawlResult = crawl_service.get_crawl(db, principal, crawl_result_id)
        if crawl.library_source_id != source.id or crawl.status != CRAWL_READY:
            raise InvalidInputError("crawl result does not belong to this source or has no text")
        basis = crawl.content or ""
    if not excerpt_in_text(clean_excerpt, basis):
        raise InvalidInputError("excerpt must appear verbatim in the cited source text")

    set_tenant_context(db, principal.tenant.id)
    record = EvidenceRecord(
        id=uuid.uuid4(),
        tenant_id=principal.tenant.id,
        spine_id=spine.id,
        library_source_id=source.id,
        crawl_result_id=crawl_result_id,
        excerpt=clean_excerpt,
        locator=clean_locator,
        created_by=principal.user.id,
    )
    db.add(record)
    db.add(
        AuditEvent(
            id=uuid.uuid4(),
            tenant_id=principal.tenant.id,
            actor_user_id=principal.user.id,
            action="evidence_add",
            entity_type="evidence_record",
            entity_id=record.id,
            detail=str(spine.id),
        )
    )
    db.commit()
    return record


def list_evidence(db: Session, principal: Principal, spine_id: uuid.UUID) -> list[EvidenceRecord]:
    # Excerpts are library text, so only library readers may list them (viewers may not).
    if principal.membership.role not in crawl_service.CRAWL_READERS:
        raise ForbiddenError("forbidden")
    spine = authoring.get_spine(db, principal, spine_id)
    set_tenant_context(db, principal.tenant.id)
    return list(
        db.scalars(
            select(EvidenceRecord)
            .where(EvidenceRecord.spine_id == spine.id)
            .order_by(EvidenceRecord.created_at, EvidenceRecord.id)
        ).all()
    )
