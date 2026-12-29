"""Crawl and evidence endpoints. Every route requires an authenticated principal (deny by default).

Role checks live in the service layer (crawl/service.py, evidence/service.py). Crawl
results and evidence are provenance only; nothing here approves or publishes content.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, NoReturn

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import DbSession, Principal_
from app.core.url_guard import fetch_text
from app.services.crawl import service as crawl_service
from app.services.crawl.models import CrawlResult
from app.services.evidence import service as evidence_service
from app.services.evidence.models import EvidenceRecord
from app.services.spine.authoring import (
    ConflictError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
    SpineError,
)

router = APIRouter(tags=["crawl", "evidence"])


def get_page_fetch() -> crawl_service.PageFetch:
    """The only page fetcher the API uses: the shared SSRF guard. Tests override this."""
    return fetch_text


PageFetchDep = Annotated[crawl_service.PageFetch, Depends(get_page_fetch)]


def _http(exc: SpineError) -> NoReturn:
    mapping: dict[type[SpineError], int] = {
        NotFoundError: status.HTTP_404_NOT_FOUND,
        ForbiddenError: status.HTTP_403_FORBIDDEN,
        ConflictError: status.HTTP_409_CONFLICT,
        InvalidInputError: 422,
    }
    code = mapping.get(type(exc), status.HTTP_400_BAD_REQUEST)
    raise HTTPException(status_code=code, detail=str(exc)) from exc


class CrawlRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    focus: str = Field(default="", max_length=2000)


class CrawlOut(BaseModel):
    id: uuid.UUID
    library_source_id: uuid.UUID
    url: str
    status: str
    method: str
    content_sha256: str | None
    content_chars: int
    error: str | None
    requested_by: uuid.UUID
    created_at: datetime


class CrawlDetailOut(CrawlOut):
    content: str | None


class EvidenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    library_source_id: uuid.UUID
    excerpt: str = Field(min_length=1, max_length=2000)
    crawl_result_id: uuid.UUID | None = None
    locator: str = Field(default="", max_length=512)


class EvidenceOut(BaseModel):
    id: uuid.UUID
    spine_id: uuid.UUID
    library_source_id: uuid.UUID
    crawl_result_id: uuid.UUID | None
    excerpt: str
    locator: str
    created_by: uuid.UUID
    created_at: datetime


def _crawl_out(result: CrawlResult) -> CrawlOut:
    return CrawlOut(
        id=result.id,
        library_source_id=result.library_source_id,
        url=result.url,
        status=result.status,
        method=result.method,
        content_sha256=result.content_sha256,
        content_chars=len(result.content or ""),
        error=result.error,
        requested_by=result.requested_by,
        created_at=result.created_at,
    )


def _evidence_out(record: EvidenceRecord) -> EvidenceOut:
    return EvidenceOut(
        id=record.id,
        spine_id=record.spine_id,
        library_source_id=record.library_source_id,
        crawl_result_id=record.crawl_result_id,
        excerpt=record.excerpt,
        locator=record.locator,
        created_by=record.created_by,
        created_at=record.created_at,
    )


@router.post(
    "/api/v1/library/{source_id}/crawls",
    status_code=status.HTTP_201_CREATED,
    response_model=CrawlOut,
)
def run_crawl(
    source_id: uuid.UUID,
    principal: Principal_,
    db: DbSession,
    fetch: PageFetchDep,
    body: CrawlRequest | None = None,
) -> CrawlOut:
    try:
        result = crawl_service.run_crawl(
            db, principal, source_id, fetch=fetch, focus=(body.focus if body else "")
        )
    except SpineError as exc:
        _http(exc)
    return _crawl_out(result)


@router.get("/api/v1/library/{source_id}/crawls", response_model=list[CrawlOut])
def list_crawls(source_id: uuid.UUID, principal: Principal_, db: DbSession) -> list[CrawlOut]:
    try:
        results = crawl_service.list_crawls(db, principal, source_id)
    except SpineError as exc:
        _http(exc)
    return [_crawl_out(result) for result in results]


@router.get("/api/v1/crawls/{crawl_id}", response_model=CrawlDetailOut)
def get_crawl(crawl_id: uuid.UUID, principal: Principal_, db: DbSession) -> CrawlDetailOut:
    try:
        result = crawl_service.get_crawl(db, principal, crawl_id)
    except SpineError as exc:
        _http(exc)
    return CrawlDetailOut(**_crawl_out(result).model_dump(), content=result.content)


@router.post(
    "/api/v1/spines/{spine_id}/evidence",
    status_code=status.HTTP_201_CREATED,
    response_model=EvidenceOut,
)
def add_evidence(
    spine_id: uuid.UUID, body: EvidenceRequest, principal: Principal_, db: DbSession
) -> EvidenceOut:
    try:
        record = evidence_service.add_evidence(
            db,
            principal,
            spine_id,
            library_source_id=body.library_source_id,
            excerpt=body.excerpt,
            crawl_result_id=body.crawl_result_id,
            locator=body.locator,
        )
    except SpineError as exc:
        _http(exc)
    return _evidence_out(record)


@router.get("/api/v1/spines/{spine_id}/evidence", response_model=list[EvidenceOut])
def list_evidence(spine_id: uuid.UUID, principal: Principal_, db: DbSession) -> list[EvidenceOut]:
    try:
        records = evidence_service.list_evidence(db, principal, spine_id)
    except SpineError as exc:
        _http(exc)
    return [_evidence_out(record) for record in records]
