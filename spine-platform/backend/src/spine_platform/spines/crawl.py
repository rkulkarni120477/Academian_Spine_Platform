"""URL source crawls (Phase E). Crawls run on the worker as CRAWL_SOURCE jobs (decision 6).

Rules follow the reference app/services/crawl/service.py:
- Writers: CREATOR and ADMIN. Readers: the library readers (CREATOR, ADMIN, SME_REVIEWER).
- Only URL library sources can be crawled. Focus text is capped at 2000 characters.
- Every fetch goes through the shared SSRF guard (HTTPS only, see DECISIONS-LOG.md).
- A failed fetch is still recorded, with a fixed error text. Crawl results are immutable.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.crawl.guard import UnsafeTargetError
from spine_platform.crawl.pages import read_page
from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.jobs import queue
from spine_platform.jobs.queue import ClaimedJob
from spine_platform.sources.pipeline import source_text_sha256
from spine_platform.sources.text import SourceTextError, fetch_public_text
from spine_platform.spines import library as spine_library
from spine_platform.spines.core import CoreActor, CoreError

CRAWL_JOB_KIND = "CRAWL_SOURCE"
MAX_FOCUS_CHARS = 2000


def _session(engine: Engine, tenant_id: uuid.UUID, user_id: uuid.UUID) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(tenant_id, user_id))


def request_crawl(
    engine: Engine, actor: CoreActor, source_id: uuid.UUID, focus: str = ""
) -> dict[str, Any]:
    spine_library._require_writer(actor)
    if len(focus) > MAX_FOCUS_CHARS:
        raise CoreError(422, "INVALID_INPUT", f"focus exceeds {MAX_FOCUS_CHARS} characters")
    source = spine_library.get_library_source(engine, actor, source_id)
    if source["source_type"] != "URL" or not source["source_url"]:
        raise CoreError(422, "INVALID_INPUT", "only URL library sources can be crawled")
    payload = {
        "library_source_id": str(source_id),
        "requested_by": str(actor.user_id),
        "focus": focus,
    }
    with _session(engine, actor.tenant_id, actor.user_id) as session, session.begin():
        job_id = queue.enqueue(
            session,
            kind=CRAWL_JOB_KIND,
            payload=payload,
            idempotency_key=f"crawl:{uuid.uuid4()}",
        )
    return {"job_id": str(job_id), "status": "QUEUED"}


def run_crawl_job(engine: Engine, job: ClaimedJob) -> dict[str, Any]:
    """Worker side: fetch the source through the guard and record the outcome."""
    source_id = uuid.UUID(job.payload["library_source_id"])
    requested_by = uuid.UUID(job.payload["requested_by"])
    focus = str(job.payload.get("focus", ""))[:MAX_FOCUS_CHARS]

    with _session(engine, job.tenant_id, requested_by) as session, session.begin():
        source = (
            session.execute(
                sa.text(
                    "SELECT source_url FROM tenant_library_sources "
                    "WHERE id = :id AND source_type = 'URL'"
                ),
                {"id": source_id},
            )
            .mappings()
            .one_or_none()
        )
    if source is None:
        raise LookupError("crawl source is missing")

    content = ""
    error = ""
    try:
        content = read_page(source["source_url"], fetch=fetch_public_text, focus=focus)
    except UnsafeTargetError:
        # Fixed text only: exception messages can name internal hosts or addresses.
        error = "URL is not permitted by the crawl guard"
    except SourceTextError:
        error = "source could not be read as text"
    status = "READY" if content.strip() else "FAILED"
    if status == "FAILED" and not error:
        error = "no readable text"

    crawl_id = uuid.uuid4()
    with _session(engine, job.tenant_id, requested_by) as session, session.begin():
        session.execute(
            sa.text(
                "INSERT INTO crawl_results (id, tenant_id, library_source_id, requested_by, url, "
                "status, method, content, content_sha256, error) VALUES (:id, :tenant, :source, "
                ":user, :url, :status, 'http_text', :content, :sha, :error)"
            ),
            {
                "id": crawl_id,
                "tenant": job.tenant_id,
                "source": source_id,
                "user": requested_by,
                "url": source["source_url"],
                "status": status,
                "content": content if status == "READY" else None,
                "sha": source_text_sha256(content) if status == "READY" else None,
                "error": (error or "no readable text")[:255] if status == "FAILED" else None,
            },
        )
        session.execute(
            sa.text(
                "INSERT INTO audit_events (id, tenant_id, actor_id, action, entity_type, "
                "entity_id, details) VALUES (:id, :tenant, :actor, 'crawl_run', 'crawl_result', "
                ":entity, CAST(:details AS jsonb))"
            ),
            {
                "id": uuid.uuid4(),
                "tenant": job.tenant_id,
                "actor": requested_by,
                "entity": str(crawl_id),
                "details": json.dumps({"detail": status}),
            },
        )
    return {"crawl_id": str(crawl_id), "status": status}


_LIST_COLUMNS = "id, library_source_id, url, status, method, content_sha256, error, created_at"


def list_crawls(engine: Engine, actor: CoreActor, source_id: uuid.UUID) -> list[dict[str, Any]]:
    spine_library._require_reader(actor)
    spine_library.get_library_source(engine, actor, source_id)
    with _session(engine, actor.tenant_id, actor.user_id) as session, session.begin():
        rows = session.execute(
            sa.text(
                f"SELECT {_LIST_COLUMNS} FROM crawl_results "
                "WHERE library_source_id = :s ORDER BY created_at DESC"
            ),
            {"s": source_id},
        ).mappings()
        return [dict(row) for row in rows]


def get_crawl(engine: Engine, actor: CoreActor, crawl_id: uuid.UUID) -> dict[str, Any]:
    spine_library._require_reader(actor)
    with _session(engine, actor.tenant_id, actor.user_id) as session, session.begin():
        row = (
            session.execute(
                sa.text(f"SELECT {_LIST_COLUMNS}, content FROM crawl_results WHERE id = :id"),
                {"id": crawl_id},
            )
            .mappings()
            .one_or_none()
        )
    if row is None:
        raise CoreError(404, "NOT_FOUND", "not found")
    return dict(row)


__all__ = ["get_crawl", "list_crawls", "request_crawl", "run_crawl_job"]
