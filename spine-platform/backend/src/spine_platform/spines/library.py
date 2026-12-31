"""Tenant-shared source library and Spine bindings (Phase E, reference model).

Rules follow the reference app/services/sources/library.py:
- Library entries are visible only inside the tenant that created them.
  There is no global publication.
- Readers: CREATOR, ADMIN, SME_REVIEWER. Writers: CREATOR, ADMIN. VIEWER has no access.
- Library entries are immutable. Only INSERT is granted to the API role (migration 0008).
- Binding a source needs spine write rights: CREATOR for owned spines, ADMIN for any spine.
- URL sources are fetched only through the SSRF-safe guard, and only over
  HTTPS (decision: HTTPS only).

Known differences, recorded in DECISIONS-LOG.md:
- URL fetch allows HTTPS only. The reference also allowed plain HTTP.
- Fetching runs inside the API process, as in the reference. Moving it to the
  worker is a later step.
"""

from __future__ import annotations

import hashlib
import uuid

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.crawl.guard import UnsafeTargetError, fetch_public_https
from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.sources.text import SourceTextError, text_from_fetch
from spine_platform.spines.core import CoreActor, CoreError, get_spine

LIBRARY_READERS = frozenset({"CREATOR", "ADMIN", "SME_REVIEWER"})
LIBRARY_WRITERS = frozenset({"CREATOR", "ADMIN"})
MAX_TITLE = 255
MAX_CONTENT_CHARS = 262_144
MAX_URL_CHARS = 2048
SOURCE_COLUMNS = (
    "id, title, source_type::text AS source_type, source_url, content_sha256, created_by"
)


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def _forbidden() -> CoreError:
    return CoreError(403, "FORBIDDEN", "forbidden")


def _invalid(message: str) -> CoreError:
    return CoreError(422, "INVALID_INPUT", message)


def _require_reader(actor: CoreActor) -> None:
    if actor.role not in LIBRARY_READERS:
        raise _forbidden()


def _require_writer(actor: CoreActor) -> None:
    if actor.role not in LIBRARY_WRITERS:
        raise _forbidden()


def _clean_title(title: str) -> str:
    clean = title.strip()
    if not clean or len(clean) > MAX_TITLE:
        raise _invalid(f"title must be 1 to {MAX_TITLE} characters")
    return clean


def _checked_content(content: str) -> str:
    if not content.strip():
        raise _invalid("source content cannot be empty")
    if len(content) > MAX_CONTENT_CHARS:
        raise _invalid(f"source content exceeds {MAX_CONTENT_CHARS} characters")
    return content


def _store(
    engine: Engine,
    actor: CoreActor,
    *,
    title: str,
    source_type: str,
    content: str,
    source_url: str | None,
) -> dict:
    source_id = uuid.uuid4()
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    with _session(engine, actor) as session, session.begin():
        session.execute(
            sa.text(
                "INSERT INTO tenant_library_sources (id, tenant_id, title, source_type, "
                "source_url, "
                "content, content_sha256, created_by) VALUES (:id, :tenant, :title, "
                "CAST(:type AS library_source_type), :url, :content, :sha, :user)"
            ),
            {
                "id": source_id,
                "tenant": actor.tenant_id,
                "title": title,
                "type": source_type,
                "url": source_url,
                "content": content,
                "sha": digest,
                "user": actor.user_id,
            },
        )
        session.execute(
            sa.text(
                "INSERT INTO audit_events (id, tenant_id, actor_id, action, entity_type, "
                "entity_id, "
                "details) VALUES (:id, :tenant, :actor, 'library_create', 'library_source', "
                ":entity, "
                "CAST(:details AS jsonb))"
            ),
            {
                "id": uuid.uuid4(),
                "tenant": actor.tenant_id,
                "actor": actor.user_id,
                "entity": str(source_id),
                "details": f'{{"detail": "{source_type}"}}',
            },
        )
        row = (
            session.execute(
                sa.text(f"SELECT {SOURCE_COLUMNS} FROM tenant_library_sources WHERE id = :id"),
                {"id": source_id},
            )
            .mappings()
            .one()
        )
    return dict(row)


def create_text_source(engine: Engine, actor: CoreActor, title: str, content: str) -> dict:
    _require_writer(actor)
    return _store(
        engine,
        actor,
        title=_clean_title(title),
        source_type="TEXT",
        content=_checked_content(content),
        source_url=None,
    )


def create_url_source(engine: Engine, actor: CoreActor, title: str, url: str) -> dict:
    _require_writer(actor)
    clean_title = _clean_title(title)
    clean_url = url.strip()
    if len(clean_url) > MAX_URL_CHARS:
        raise _invalid("url is too long")
    try:
        result = fetch_public_https(clean_url)
        text = text_from_fetch(result)
    except (UnsafeTargetError, SourceTextError) as exc:
        raise _invalid(str(exc)) from exc
    return _store(
        engine,
        actor,
        title=clean_title,
        source_type="URL",
        content=_checked_content(text),
        source_url=clean_url,
    )


def list_library(engine: Engine, actor: CoreActor) -> list[dict]:
    _require_reader(actor)
    with _session(engine, actor) as session, session.begin():
        rows = session.execute(
            sa.text(f"SELECT {SOURCE_COLUMNS} FROM tenant_library_sources ORDER BY created_at DESC")
        ).mappings()
        return [dict(row) for row in rows]


def get_library_source(engine: Engine, actor: CoreActor, source_id: uuid.UUID) -> dict:
    _require_reader(actor)
    with _session(engine, actor) as session, session.begin():
        row = (
            session.execute(
                sa.text(
                    f"SELECT {SOURCE_COLUMNS}, content FROM tenant_library_sources WHERE id = :id"
                ),
                {"id": source_id},
            )
            .mappings()
            .one_or_none()
        )
    if row is None:
        raise CoreError(404, "NOT_FOUND", "not found")
    return dict(row)


def require_spine_writer(engine: Engine, actor: CoreActor, spine_id: uuid.UUID) -> None:
    get_spine(engine, actor, spine_id)  # visibility: 404 for other tenants
    if actor.role == "ADMIN":
        return
    if actor.role != "CREATOR":
        raise _forbidden()
    with _session(engine, actor) as session, session.begin():
        owner = session.execute(
            sa.text("SELECT created_by FROM spines WHERE id = :id"), {"id": spine_id}
        ).scalar_one()
    if owner != actor.user_id:
        raise _forbidden()


def bind_source(
    engine: Engine, actor: CoreActor, spine_id: uuid.UUID, source_id: uuid.UUID
) -> dict:
    _require_reader(actor)
    require_spine_writer(engine, actor, spine_id)
    get_library_source(engine, actor, source_id)
    with _session(engine, actor) as session, session.begin():
        clash = session.execute(
            sa.text(
                "SELECT 1 FROM spine_source_bindings WHERE spine_id = :s AND library_source_id = :l"
            ),
            {"s": spine_id, "l": source_id},
        ).first()
        if clash is not None:
            raise CoreError(409, "CONFLICT", "source is already bound to this Spine")
        session.execute(
            sa.text(
                "INSERT INTO spine_source_bindings (id, tenant_id, spine_id, library_source_id, "
                "bound_by) VALUES (:id, :tenant, :s, :l, :user)"
            ),
            {
                "id": uuid.uuid4(),
                "tenant": actor.tenant_id,
                "s": spine_id,
                "l": source_id,
                "user": actor.user_id,
            },
        )
    return get_library_source(engine, actor, source_id)


def list_bindings(engine: Engine, actor: CoreActor, spine_id: uuid.UUID) -> list[dict]:
    _require_reader(actor)
    get_spine(engine, actor, spine_id)
    with _session(engine, actor) as session, session.begin():
        rows = session.execute(
            sa.text(
                "SELECT l.id, l.title, l.source_type::text AS source_type, l.source_url, "
                "l.content_sha256, l.created_by FROM tenant_library_sources l "
                "JOIN spine_source_bindings b ON b.library_source_id = l.id "
                "WHERE b.spine_id = :s ORDER BY l.title"
            ),
            {"s": spine_id},
        ).mappings()
        return [dict(row) for row in rows]


__all__ = [
    "bind_source",
    "create_text_source",
    "create_url_source",
    "get_library_source",
    "list_bindings",
    "list_library",
]
