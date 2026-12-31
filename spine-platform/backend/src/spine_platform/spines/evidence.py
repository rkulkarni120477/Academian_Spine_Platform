"""Evidence records: verbatim excerpts from library sources, linked to a Spine (Phase E).

Rules follow the reference app/services/evidence/service.py:
- An excerpt must appear verbatim, after whitespace normalisation, in the cited text: the READY
  crawl result when one is given, otherwise the library source content.
- Writers: the spine writer (CREATOR for owned spines, ADMIN for any). Readers: library readers
  only, so VIEWER cannot list excerpts.
- Evidence is provenance only. It never approves, publishes or changes Spine content.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.spines import library as spine_library
from spine_platform.spines.core import CoreActor, CoreError, get_spine

MAX_EXCERPT_CHARS = 2000
MAX_LOCATOR_CHARS = 512


def normalize_space(text: str) -> str:
    return " ".join(text.split())


def excerpt_in_text(excerpt: str, text: str) -> bool:
    needle = normalize_space(excerpt)
    return bool(needle) and needle in normalize_space(text)


def _session(engine: Engine, actor: CoreActor) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(actor.tenant_id, actor.user_id))


def add_evidence(
    engine: Engine,
    actor: CoreActor,
    spine_id: uuid.UUID,
    *,
    library_source_id: uuid.UUID,
    excerpt: str,
    crawl_result_id: uuid.UUID | None = None,
    locator: str = "",
) -> dict[str, Any]:
    spine_library.require_spine_writer(engine, actor, spine_id)
    source = spine_library.get_library_source(engine, actor, library_source_id)

    clean_excerpt = excerpt.strip()
    if not clean_excerpt or len(clean_excerpt) > MAX_EXCERPT_CHARS:
        raise CoreError(
            422, "INVALID_INPUT", f"excerpt must be 1 to {MAX_EXCERPT_CHARS} characters"
        )
    clean_locator = locator.strip()
    if len(clean_locator) > MAX_LOCATOR_CHARS:
        raise CoreError(422, "INVALID_INPUT", f"locator exceeds {MAX_LOCATOR_CHARS} characters")

    basis = source["content"]
    if crawl_result_id is not None:
        with _session(engine, actor) as session, session.begin():
            crawl = (
                session.execute(
                    sa.text(
                        "SELECT library_source_id, status, content "
                        "FROM crawl_results WHERE id = :id"
                    ),
                    {"id": crawl_result_id},
                )
                .mappings()
                .one_or_none()
            )
        if crawl is None:
            raise CoreError(404, "NOT_FOUND", "not found")
        if crawl["library_source_id"] != source["id"] or crawl["status"] != "READY":
            raise CoreError(
                422, "INVALID_INPUT", "crawl result does not belong to this source or has no text"
            )
        basis = crawl["content"] or ""
    if not excerpt_in_text(clean_excerpt, basis):
        raise CoreError(
            422, "INVALID_INPUT", "excerpt must appear verbatim in the cited source text"
        )

    evidence_id = uuid.uuid4()
    with _session(engine, actor) as session, session.begin():
        session.execute(
            sa.text(
                "INSERT INTO evidence_records (id, tenant_id, spine_id, library_source_id, "
                "crawl_result_id, excerpt, locator, created_by) VALUES (:id, :tenant, :spine, "
                ":source, :crawl, :excerpt, :locator, :user)"
            ),
            {
                "id": evidence_id,
                "tenant": actor.tenant_id,
                "spine": spine_id,
                "source": source["id"],
                "crawl": crawl_result_id,
                "excerpt": clean_excerpt,
                "locator": clean_locator,
                "user": actor.user_id,
            },
        )
        session.execute(
            sa.text(
                "INSERT INTO audit_events (id, tenant_id, actor_id, action, entity_type, "
                "entity_id, spine_id, details) VALUES (:id, :tenant, :actor, 'evidence_add', "
                "'evidence_record', :entity, :spine, CAST(:details AS jsonb))"
            ),
            {
                "id": uuid.uuid4(),
                "tenant": actor.tenant_id,
                "actor": actor.user_id,
                "entity": str(evidence_id),
                "spine": spine_id,
                "details": json.dumps({"detail": "evidence added"}),
            },
        )
    return {
        "id": str(evidence_id),
        "spine_id": str(spine_id),
        "library_source_id": str(source["id"]),
        "crawl_result_id": str(crawl_result_id) if crawl_result_id else None,
        "excerpt": clean_excerpt,
        "locator": clean_locator,
    }


def list_evidence(engine: Engine, actor: CoreActor, spine_id: uuid.UUID) -> list[dict[str, Any]]:
    spine_library._require_reader(actor)
    get_spine(engine, actor, spine_id)
    with _session(engine, actor) as session, session.begin():
        rows = session.execute(
            sa.text(
                "SELECT id, spine_id, library_source_id, crawl_result_id, excerpt, locator, "
                "created_at FROM evidence_records WHERE spine_id = :s "
                "ORDER BY created_at, id"
            ),
            {"s": spine_id},
        ).mappings()
        return [dict(row) for row in rows]


__all__ = ["add_evidence", "excerpt_in_text", "list_evidence", "normalize_space"]
