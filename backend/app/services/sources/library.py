"""Tenant-shared source library and Spine bindings.

Library entries are visible only within the tenant that created them. There is no
global publication path (decision confirmed 2026-12-28). URL sources are fetched only
through the SSRF-safe guard.
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.url_guard import FetchError, UnsafeUrlError, fetch_text
from app.db.models import (
    AuditEvent,
    LibrarySource,
    MembershipRole,
    SourceType,
    Spine,
    SpineSourceBinding,
)
from app.db.session import set_tenant_context
from app.services.identity import Principal
from app.services.spine.authoring import (
    ConflictError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
    require_writer,
)

MAX_SOURCE_CHARS = 262_144
LIBRARY_READERS: frozenset[MembershipRole] = frozenset(
    {MembershipRole.CREATOR, MembershipRole.ADMIN, MembershipRole.SME_REVIEWER}
)
LIBRARY_WRITERS: frozenset[MembershipRole] = frozenset(
    {MembershipRole.CREATOR, MembershipRole.ADMIN}
)

FetchFn = Callable[[str], str]


def _ctx(db: Session, principal: Principal) -> None:
    set_tenant_context(db, principal.tenant.id)


def _require_library_reader(principal: Principal) -> None:
    if principal.membership.role not in LIBRARY_READERS:
        raise ForbiddenError("forbidden")


def _require_library_writer(principal: Principal) -> None:
    if principal.membership.role not in LIBRARY_WRITERS:
        raise ForbiddenError("forbidden")


def _clean_title(title: str) -> str:
    clean = title.strip()
    if not clean or len(clean) > 255:
        raise InvalidInputError("title must be 1 to 255 characters")
    return clean


def _checked_content(content: str) -> str:
    if not content.strip():
        raise InvalidInputError("source content cannot be empty")
    if len(content) > MAX_SOURCE_CHARS:
        raise InvalidInputError(f"source content exceeds {MAX_SOURCE_CHARS} characters")
    return content


def _store(
    db: Session,
    principal: Principal,
    *,
    title: str,
    source_type: SourceType,
    content: str,
    source_url: str | None,
) -> LibrarySource:
    source = LibrarySource(
        id=uuid.uuid4(),
        tenant_id=principal.tenant.id,
        title=title,
        source_type=source_type,
        source_url=source_url,
        content=content,
        content_sha256=hashlib.sha256(content.encode("utf-8")).hexdigest(),
        created_by=principal.user.id,
    )
    db.add(source)
    db.add(
        AuditEvent(
            id=uuid.uuid4(),
            tenant_id=principal.tenant.id,
            actor_user_id=principal.user.id,
            action="library_create",
            entity_type="library_source",
            entity_id=source.id,
            detail=source_type.value,
        )
    )
    db.commit()
    return source


def create_text_source(
    db: Session, principal: Principal, title: str, content: str
) -> LibrarySource:
    _require_library_writer(principal)
    _ctx(db, principal)
    return _store(
        db,
        principal,
        title=_clean_title(title),
        source_type=SourceType.TEXT,
        content=_checked_content(content),
        source_url=None,
    )


def create_url_source(
    db: Session,
    principal: Principal,
    title: str,
    url: str,
    *,
    fetch: FetchFn = fetch_text,
) -> LibrarySource:
    _require_library_writer(principal)
    _ctx(db, principal)
    clean_title = _clean_title(title)
    try:
        text = fetch(url)
    except UnsafeUrlError as exc:
        raise InvalidInputError(str(exc)) from exc
    except FetchError as exc:
        raise InvalidInputError(str(exc)) from exc
    return _store(
        db,
        principal,
        title=clean_title,
        source_type=SourceType.URL,
        content=_checked_content(text),
        source_url=url.strip(),
    )


def list_library(db: Session, principal: Principal) -> list[LibrarySource]:
    _require_library_reader(principal)
    _ctx(db, principal)
    return list(db.scalars(select(LibrarySource).order_by(LibrarySource.created_at.desc())).all())


def get_library_source(db: Session, principal: Principal, source_id: uuid.UUID) -> LibrarySource:
    _require_library_reader(principal)
    _ctx(db, principal)
    source = db.scalar(select(LibrarySource).where(LibrarySource.id == source_id))
    if source is None:
        raise NotFoundError("not found")
    return source


def bind_source(
    db: Session, principal: Principal, spine: Spine, source: LibrarySource
) -> SpineSourceBinding:
    require_writer(principal, spine)
    _ctx(db, principal)
    binding = SpineSourceBinding(
        id=uuid.uuid4(),
        tenant_id=principal.tenant.id,
        spine_id=spine.id,
        library_source_id=source.id,
        bound_by=principal.user.id,
    )
    db.add(binding)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("source is already bound to this Spine") from exc
    return binding


def list_bindings(db: Session, principal: Principal, spine: Spine) -> list[LibrarySource]:
    _require_library_reader(principal)
    _ctx(db, principal)
    return list(
        db.scalars(
            select(LibrarySource)
            .join(SpineSourceBinding, SpineSourceBinding.library_source_id == LibrarySource.id)
            .where(SpineSourceBinding.spine_id == spine.id)
            .order_by(LibrarySource.title)
        ).all()
    )
