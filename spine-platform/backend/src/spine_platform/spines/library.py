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
from typing import Any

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
    "id, title, source_type::text AS source_type, source_url, content_sha256, created_by, "
    "created_at, updated_at, category::text AS category, name, description, source_key, "
    "state_code, normalized_url, original_filename, content_type, size_bytes, s3_key, "
    "crawl_status, is_active, latest_revision_number, successful_revision_id, "
    "successful_focus_text, item_count, error_detail, crawled_at, "
    "source_url AS url, metadata_json AS metadata, "
    "(is_active AND successful_revision_id IS NOT NULL AND COALESCE(item_count, 0) > 0) AS usable"
)
LIBRARY_CRAWL_STATUSES = (
    "DRAFT",
    "PENDING",
    "QUEUED",
    "CRAWLING",
    "COMPLETED",
    "PARTIALLY_COMPLETED",
    "FAILED",
)
LIBRARY_CATEGORIES = ("STATE_STANDARD", "ADVANCE_CTE", "CERTIFICATE")
LIST_MAX_LIMIT = 200


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def _forbidden() -> CoreError:
    return CoreError(403, "FORBIDDEN", "forbidden")


def _invalid(message: str) -> CoreError:
    return CoreError(422, "INVALID_INPUT", message)


def _require_reader(actor: CoreActor) -> None:
    if not actor.roles.intersection(LIBRARY_READERS):
        raise _forbidden()


def _require_writer(actor: CoreActor) -> None:
    if not actor.roles.intersection(LIBRARY_WRITERS):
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
                "source_url, content, content_sha256, created_by, name, normalized_url) "
                "VALUES (:id, :tenant, :title, CAST(:type AS library_source_type), :url, "
                ":content, :sha, :user, :title, :url)"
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


def list_library(
    engine: Engine,
    actor: CoreActor,
    *,
    limit: int = 50,
    offset: int = 0,
    category: str | None = None,
    crawl_status: str | None = None,
    source_key: str | None = None,
    q: str | None = None,
    active: bool | None = None,
    usable: bool | None = None,
) -> dict[str, Any]:
    """Reference envelope {items, total}, newest first."""
    _require_reader(actor)
    limit = max(1, min(limit, LIST_MAX_LIMIT))
    offset = max(0, offset)
    if category is not None and category not in LIBRARY_CATEGORIES:
        raise CoreError(422, "VALIDATION_FAILED", "Invalid library category filter")
    if crawl_status is not None and crawl_status not in LIBRARY_CRAWL_STATUSES:
        raise CoreError(422, "VALIDATION_FAILED", "Invalid crawl status filter")
    clauses = ["TRUE"]
    params: dict[str, Any] = {"limit": limit, "offset": offset}
    if category is not None:
        clauses.append("category::text = :category")
        params["category"] = category
    if crawl_status is not None:
        clauses.append("crawl_status = :crawl_status")
        params["crawl_status"] = crawl_status
    if source_key is not None:
        clauses.append("source_key = :source_key")
        params["source_key"] = source_key
    needle = q.strip() if q else ""
    if needle:
        escaped = needle.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        clauses.append("(name ILIKE :q OR description ILIKE :q)")
        params["q"] = f"%{escaped}%"
    if active is not None:
        clauses.append("is_active = :active")
        params["active"] = active
    if usable is not None:
        # Reference rule: active, a successful crawl revision, and at least one item.
        usable_sql = (
            "(is_active AND successful_revision_id IS NOT NULL AND COALESCE(item_count, 0) > 0)"
        )
        clauses.append(usable_sql if usable else f"NOT {usable_sql}")
    where = " AND ".join(clauses)
    with _session(engine, actor) as session, session.begin():
        total = session.execute(
            sa.text(f"SELECT count(*) FROM tenant_library_sources WHERE {where}"), params
        ).scalar_one()
        rows = (
            session.execute(
                sa.text(
                    f"SELECT {SOURCE_COLUMNS} FROM tenant_library_sources WHERE {where} "
                    "ORDER BY created_at DESC, id DESC LIMIT :limit OFFSET :offset"
                ),
                params,
            )
            .mappings()
            .all()
        )
    return {"items": [dict(row) for row in rows], "total": int(total)}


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
    if "ADMIN" in actor.roles:
        return
    if "CREATOR" not in actor.roles:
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
