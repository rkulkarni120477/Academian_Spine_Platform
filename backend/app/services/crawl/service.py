"""Crawl a URL library source through the shared SSRF guard and store the result as evidence.

Every fetch goes through ``fetch``, which defaults to ``app.core.url_guard.fetch_text``.
Callers may pass another callable (tests use fakes). No other fetch path exists here.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.url_guard import FetchError, UnsafeUrlError, fetch_text
from app.db.models import AuditEvent, MembershipRole, SourceType
from app.db.session import set_tenant_context
from app.services.crawl.models import CRAWL_FAILED, CRAWL_READY, CrawlResult
from app.services.crawl.pages import read_page
from app.services.identity import Principal
from app.services.sources import library
from app.services.sources.pipeline import source_text_sha256
from app.services.spine.authoring import ForbiddenError, InvalidInputError, NotFoundError

PageFetch = Callable[[str], str]
MAX_FOCUS_CHARS = 2000
CRAWL_WRITERS: frozenset[MembershipRole] = frozenset({MembershipRole.CREATOR, MembershipRole.ADMIN})
CRAWL_READERS: frozenset[MembershipRole] = library.LIBRARY_READERS


def _require_reader(principal: Principal) -> None:
    if principal.membership.role not in CRAWL_READERS:
        raise ForbiddenError("forbidden")


def _require_writer(principal: Principal) -> None:
    if principal.membership.role not in CRAWL_WRITERS:
        raise ForbiddenError("forbidden")


def run_crawl(
    db: Session,
    principal: Principal,
    source_id: uuid.UUID,
    *,
    fetch: PageFetch = fetch_text,
    focus: str = "",
) -> CrawlResult:
    """Fetch the source URL now and record the outcome. A failed fetch is still recorded."""
    _require_writer(principal)
    if len(focus) > MAX_FOCUS_CHARS:
        raise InvalidInputError(f"focus exceeds {MAX_FOCUS_CHARS} characters")
    source = library.get_library_source(db, principal, source_id)
    if source.source_type != SourceType.URL or not source.source_url:
        raise InvalidInputError("only URL library sources can be crawled")

    url = source.source_url
    content = ""
    error = ""
    try:
        content = read_page(url, fetch=fetch, focus=focus)
    except (UnsafeUrlError, FetchError) as exc:
        error = str(exc)
    status = CRAWL_READY if content.strip() else CRAWL_FAILED
    if status == CRAWL_FAILED and not error:
        error = "no readable text"

    set_tenant_context(db, principal.tenant.id)
    result = CrawlResult(
        id=uuid.uuid4(),
        tenant_id=principal.tenant.id,
        library_source_id=source.id,
        requested_by=principal.user.id,
        url=url,
        status=status,
        method="http_text",
        content=content if status == CRAWL_READY else None,
        content_sha256=source_text_sha256(content) if status == CRAWL_READY else None,
        error=error[:255] or None,
    )
    db.add(result)
    db.add(
        AuditEvent(
            id=uuid.uuid4(),
            tenant_id=principal.tenant.id,
            actor_user_id=principal.user.id,
            action="crawl_run",
            entity_type="crawl_result",
            entity_id=result.id,
            detail=status,
        )
    )
    db.commit()
    return result


def list_crawls(db: Session, principal: Principal, source_id: uuid.UUID) -> list[CrawlResult]:
    _require_reader(principal)
    library.get_library_source(db, principal, source_id)
    set_tenant_context(db, principal.tenant.id)
    return list(
        db.scalars(
            select(CrawlResult)
            .where(CrawlResult.library_source_id == source_id)
            .order_by(CrawlResult.created_at.desc())
        ).all()
    )


def get_crawl(db: Session, principal: Principal, crawl_id: uuid.UUID) -> CrawlResult:
    _require_reader(principal)
    set_tenant_context(db, principal.tenant.id)
    result = db.scalar(select(CrawlResult).where(CrawlResult.id == crawl_id))
    if result is None:
        raise NotFoundError("not found")
    return result
