"""Generation jobs: request (API), run (worker) and read (API). Phase E.

Rules follow the reference app/services/generation/jobs.py and runner.py:
- Only the owning CREATOR or an ADMIN may request generation for a Spine.
- The requester, or an ADMIN, may read a job.
- A run creates a NEW DRAFT version. Existing versions are never read for update, so approved
  and published content is untouched. No code path here sets a status other than DRAFT.
- Failures store a fixed code only. Provider text is never persisted.

Known differences, recorded in DECISIONS-LOG.md:
- The reference inserts the version as GENERATING and then DRAFT. The target inserts DRAFT in
  the same transaction, because the status trigger blocks runtime writes to DRAFT.
- The reference checkpoints the raw model reply for retries. The target does not yet, so a
  retry calls the model again.
- The reference marks a run with no valid rows as terminal. The target retries it through the
  queue, up to the queue's attempt limit.
"""

from __future__ import annotations

import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.export.national import NATIONAL_FIELDS
from spine_platform.generation.pipeline import SYSTEM_PROMPT, ChatProvider, validate_candidates
from spine_platform.jobs import queue
from spine_platform.jobs.queue import ClaimedJob
from spine_platform.spines import library as spine_library
from spine_platform.spines.core import CoreActor, CoreError

JOB_KIND = "GENERATE_SPINE"
MAX_SOURCE_CHARS = 262_144  # mirrors the reference default generation_max_source_chars
MAX_ROWS = 200  # mirrors the reference default generation_max_rows
_WRITER_ROLES = frozenset({"CREATOR", "ADMIN"})


class GenerationInputsMissing(RuntimeError):
    """Source or Spine no longer exists when the worker runs. Safe to show."""


class NoValidRows(RuntimeError):
    """The model reply produced no row that passes the 14-column contract. Safe to show."""


def _session(engine: Engine, tenant_id: uuid.UUID, user_id: uuid.UUID) -> TenantSession:
    return TenantSession(engine, scope=TenantContext(tenant_id, user_id))


def request_generation(
    engine: Engine, actor: CoreActor, spine_id: uuid.UUID, library_source_id: uuid.UUID
) -> dict[str, Any]:
    if not actor.roles.intersection(_WRITER_ROLES):
        raise CoreError(403, "FORBIDDEN", "forbidden")
    spine_library.require_spine_writer(engine, actor, spine_id)
    source = spine_library.get_library_source(engine, actor, library_source_id)
    if len(source["content"]) > MAX_SOURCE_CHARS:
        raise CoreError(422, "INVALID_INPUT", "source is too large for generation")
    payload = {
        "spine_id": str(spine_id),
        "library_source_id": str(library_source_id),
        "requested_by": str(actor.user_id),
    }
    with _session(engine, actor.tenant_id, actor.user_id) as session, session.begin():
        job_id = queue.enqueue(
            session,
            kind=JOB_KIND,
            payload=payload,
            idempotency_key=f"generate:{uuid.uuid4()}",
        )
    return {"job_id": str(job_id), "status": "QUEUED"}


def read_generation_job(engine: Engine, actor: CoreActor, job_id: uuid.UUID) -> dict[str, Any]:
    job = queue.read_job(engine, actor.tenant_id, job_id)
    if job is None or job["kind"] != JOB_KIND:
        raise CoreError(404, "NOT_FOUND", "not found")
    requested_by = (job["payload"] or {}).get("requested_by")
    if requested_by != str(actor.user_id) and "ADMIN" not in actor.roles:
        raise CoreError(404, "NOT_FOUND", "not found")
    return {
        "job_id": str(job["id"]),
        "status": job["status"],
        "attempts": job["attempts"],
        "max_attempts": job["max_attempts"],
        "result": job["result"],
    }


def run_generation_job(engine: Engine, job: ClaimedJob, provider: ChatProvider) -> dict[str, Any]:
    spine_id = uuid.UUID(job.payload["spine_id"])
    source_id = uuid.UUID(job.payload["library_source_id"])
    requested_by = uuid.UUID(job.payload["requested_by"])

    with _session(engine, job.tenant_id, requested_by) as session, session.begin():
        source = session.execute(
            sa.text("SELECT content FROM tenant_library_sources WHERE id = :id"), {"id": source_id}
        ).one_or_none()
        spine = session.execute(
            sa.text("SELECT id FROM spines WHERE id = :id"), {"id": spine_id}
        ).one_or_none()
    if source is None or spine is None:
        raise GenerationInputsMissing("generation inputs are missing")

    # The model call runs outside any database transaction, so no lock is held during it.
    raw = provider.complete(system=SYSTEM_PROMPT, user="SOURCE:\n" + source.content)
    outcome = validate_candidates(raw, source.content, max_rows=MAX_ROWS)
    rows = outcome["rows"]
    if not rows:
        raise NoValidRows("no row passed the contract")

    version_id = uuid.uuid4()
    with _session(engine, job.tenant_id, requested_by) as session, session.begin():
        session.execute(
            sa.text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"spine-version:{spine_id}"},
        )
        number = session.execute(
            sa.text(
                "SELECT COALESCE(MAX(version_number), 0) + 1 FROM spine_versions "
                "WHERE spine_id = :s"
            ),
            {"s": spine_id},
        ).scalar_one()
        session.execute(
            sa.text(
                "INSERT INTO spine_versions (id, tenant_id, spine_id, version_number, status, "
                "created_by, change_summary) "
                "VALUES (:id, :tenant, :s, :n, 'DRAFT', :user, :summary)"
            ),
            {
                "id": version_id,
                "tenant": job.tenant_id,
                "s": spine_id,
                "n": number,
                "user": requested_by,
                "summary": f"Generated from library source {source_id}",
            },
        )
        columns = ", ".join(_national_columns())
        names = ", ".join(f":{c}" for c in _national_columns())
        for position, row in enumerate(rows, start=1):
            params = {c: row.get(c, "") for c in _national_columns()}
            params["suggested_instr_hours"] = int(params["suggested_instr_hours"] or 0)
            session.execute(
                sa.text(
                    f"INSERT INTO spine_rows (id, tenant_id, spine_version_id, row_order, "
                    f"certificates, {columns}) VALUES (:id, :tenant, :v, :pos, '[]', {names})"
                ),
                {
                    "id": uuid.uuid4(),
                    "tenant": job.tenant_id,
                    "v": version_id,
                    "pos": position,
                    **params,
                },
            )
        session.execute(
            sa.text(
                "INSERT INTO audit_events (id, tenant_id, actor_id, action, entity_type, "
                "entity_id, spine_id, version_id, details) VALUES (:id, :tenant, :actor, "
                "'generation_succeeded', 'spine_version', :entity, :spine, :version, "
                "CAST(:details AS jsonb))"
            ),
            {
                "id": uuid.uuid4(),
                "tenant": job.tenant_id,
                "actor": requested_by,
                "entity": str(version_id),
                "spine": spine_id,
                "version": version_id,
                "details": f'{{"detail": "rows={len(rows)} dropped={len(outcome["dropped"])}"}}',
            },
        )
    return {
        "version_id": str(version_id),
        "row_count": len(rows),
        "dropped_count": len(outcome["dropped"]),
    }


def _national_columns() -> tuple[str, ...]:
    return NATIONAL_FIELDS
