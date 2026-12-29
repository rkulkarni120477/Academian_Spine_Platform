"""Source library and Spine source bindings. Tenant-shared only; every route is authenticated."""

from __future__ import annotations

import uuid
from typing import NoReturn

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import DbSession, Principal_
from app.api.routes.spines import _load_spine
from app.db.models import LibrarySource
from app.services.sources import library
from app.services.spine.authoring import (
    ConflictError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
    SpineError,
)

router = APIRouter(tags=["library"])


def _http(exc: SpineError) -> NoReturn:
    mapping: dict[type[SpineError], int] = {
        NotFoundError: status.HTTP_404_NOT_FOUND,
        ForbiddenError: status.HTTP_403_FORBIDDEN,
        ConflictError: status.HTTP_409_CONFLICT,
        InvalidInputError: 422,
    }
    code = mapping.get(type(exc), status.HTTP_400_BAD_REQUEST)
    raise HTTPException(status_code=code, detail=str(exc)) from exc


class TextSourceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=262_144)


class UrlSourceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=255)
    url: str = Field(min_length=8, max_length=2048)


class BindRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    library_source_id: uuid.UUID


class SourceOut(BaseModel):
    id: uuid.UUID
    title: str
    source_type: str
    source_url: str | None
    content_sha256: str
    created_by: uuid.UUID


class SourceDetailOut(SourceOut):
    content: str


def _out(source: LibrarySource) -> SourceOut:
    return SourceOut(
        id=source.id,
        title=source.title,
        source_type=source.source_type.value,
        source_url=source.source_url,
        content_sha256=source.content_sha256,
        created_by=source.created_by,
    )


@router.post("/api/v1/library/text", status_code=status.HTTP_201_CREATED, response_model=SourceOut)
def create_text(body: TextSourceRequest, principal: Principal_, db: DbSession) -> SourceOut:
    try:
        source = library.create_text_source(db, principal, body.title, body.content)
    except SpineError as exc:
        _http(exc)
    return _out(source)


@router.post("/api/v1/library/url", status_code=status.HTTP_201_CREATED, response_model=SourceOut)
def create_url(body: UrlSourceRequest, principal: Principal_, db: DbSession) -> SourceOut:
    try:
        source = library.create_url_source(db, principal, body.title, body.url)
    except SpineError as exc:
        _http(exc)
    return _out(source)


@router.get("/api/v1/library", response_model=list[SourceOut])
def list_library(principal: Principal_, db: DbSession) -> list[SourceOut]:
    try:
        sources = library.list_library(db, principal)
    except SpineError as exc:
        _http(exc)
    return [_out(s) for s in sources]


@router.get("/api/v1/library/{source_id}", response_model=SourceDetailOut)
def get_source(source_id: uuid.UUID, principal: Principal_, db: DbSession) -> SourceDetailOut:
    try:
        source = library.get_library_source(db, principal, source_id)
    except SpineError as exc:
        _http(exc)
    base = _out(source)
    return SourceDetailOut(**base.model_dump(), content=source.content)


@router.post(
    "/api/v1/spines/{spine_id}/sources",
    status_code=status.HTTP_201_CREATED,
    response_model=SourceOut,
)
def bind_source(
    spine_id: uuid.UUID, body: BindRequest, principal: Principal_, db: DbSession
) -> SourceOut:
    try:
        spine = _load_spine(db, principal, spine_id)
        source = library.get_library_source(db, principal, body.library_source_id)
        library.bind_source(db, principal, spine, source)
    except SpineError as exc:
        _http(exc)
    return _out(source)


@router.get("/api/v1/spines/{spine_id}/sources", response_model=list[SourceOut])
def list_spine_sources(
    spine_id: uuid.UUID, principal: Principal_, db: DbSession
) -> list[SourceOut]:
    try:
        spine = _load_spine(db, principal, spine_id)
        sources = library.list_bindings(db, principal, spine)
    except SpineError as exc:
        _http(exc)
    return [_out(s) for s in sources]
