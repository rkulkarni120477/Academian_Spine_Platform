"""PostgreSQL job queue: enqueue, guarded claim, fenced completion and retry.

- Enqueue runs in a tenant-bound API session. Duplicate idempotency keys return the existing job.
- Claim calls ``claim_next_job`` on the worker connection (no tenant context is needed; the
  function returns exactly one due job and sets its lease atomically).
- Completion, retry and terminal failure run in a tenant-bound session and only apply while the
  caller still holds the lease (fencing), so a stale worker cannot overwrite a newer claim.
- Queue records never store exception messages, only exception class names.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from spine_platform.db.session import TenantContext, TenantSession

JOB_KINDS = frozenset({"CRAWL_SOURCE", "GENERATE_SPINE", "GENERATE_K12", "ENRICH_SPINE"})
DEFAULT_MAX_ATTEMPTS = 5
BASE_BACKOFF_SECONDS = 30
MAX_BACKOFF_SECONDS = 900
LEASE_SECONDS = 600
MAX_ERROR_CHARS = 200


@dataclass(frozen=True)
class ClaimedJob:
    id: uuid.UUID
    tenant_id: uuid.UUID
    kind: str
    payload: dict[str, Any]
    attempts: int
    max_attempts: int
    lease_owner: str


def backoff_seconds(attempts: int) -> int:
    """Delay after failed attempt ``attempts`` (1-based): 30, 60, 120, ... capped at 900."""
    if attempts < 1:
        raise ValueError("attempts is 1-based")
    return min(BASE_BACKOFF_SECONDS * (2 ** (attempts - 1)), MAX_BACKOFF_SECONDS)


def sanitize_error(exc: BaseException) -> str:
    return type(exc).__name__[:MAX_ERROR_CHARS]


def enqueue(
    session: TenantSession,
    *,
    kind: str,
    payload: dict[str, Any],
    idempotency_key: str,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
) -> uuid.UUID:
    if kind not in JOB_KINDS:
        raise ValueError("unknown job kind")
    tenant_id = session._scope.tenant_id
    new_id = uuid.uuid4()
    inserted = session.execute(
        sa.text(
            """
            INSERT INTO job_queue
              (id, tenant_id, kind, status, payload, idempotency_key, max_attempts)
            VALUES (:id, :tenant, :kind, 'QUEUED', CAST(:payload AS jsonb), :key, :max)
            ON CONFLICT (tenant_id, idempotency_key) DO NOTHING
            RETURNING id
            """
        ),
        {
            "id": new_id,
            "tenant": tenant_id,
            "kind": kind,
            "payload": _json(payload),
            "key": idempotency_key,
            "max": max_attempts,
        },
    ).scalar_one_or_none()
    if inserted is not None:
        return inserted
    return session.execute(
        sa.text("SELECT id FROM job_queue WHERE tenant_id = :tenant AND idempotency_key = :key"),
        {"tenant": tenant_id, "key": idempotency_key},
    ).scalar_one()


def claim_next(
    engine: Engine, *, owner: str, lease_seconds: int = LEASE_SECONDS
) -> ClaimedJob | None:
    with engine.begin() as connection:
        row = (
            connection.execute(
                sa.text("SELECT * FROM claim_next_job(:owner, :lease)"),
                {"owner": owner, "lease": lease_seconds},
            )
            .mappings()
            .one_or_none()
        )
    if row is None:
        return None
    return ClaimedJob(
        id=row["id"],
        tenant_id=row["tenant_id"],
        kind=row["kind"],
        payload=dict(row["payload"]),
        attempts=row["attempts"],
        max_attempts=row["max_attempts"],
        lease_owner=row["lease_owner"],
    )


def complete(engine: Engine, job: ClaimedJob, *, result: dict[str, Any]) -> bool:
    with TenantSession(engine, scope=TenantContext(job.tenant_id)) as session, session.begin():
        updated = session.execute(
            sa.text(
                """
                UPDATE job_queue
                   SET status = 'SUCCEEDED', result = CAST(:result AS jsonb),
                       lease_owner = NULL, lease_expires_at = NULL, last_error = NULL,
                       updated_at = now()
                 WHERE id = :id AND status = 'RUNNING' AND lease_owner = :owner
                """
            ),
            {"result": _json(result), "id": job.id, "owner": job.lease_owner},
        ).rowcount
    return updated == 1


def fail(
    engine: Engine,
    job: ClaimedJob,
    *,
    exc: BaseException,
) -> str:
    """Schedule a retry, or make the job terminal after the last attempt. Returns the new status."""
    retry_after = timedelta(seconds=backoff_seconds(job.attempts))
    terminal = job.attempts >= job.max_attempts
    with TenantSession(engine, scope=TenantContext(job.tenant_id)) as session, session.begin():
        status = session.execute(
            sa.text(
                """
                UPDATE job_queue
                   SET status = CASE WHEN :terminal THEN 'FAILED' ELSE 'QUEUED' END,
                       run_after = now() + CAST(:delay AS interval),
                       lease_owner = NULL, lease_expires_at = NULL,
                       last_error = :error, updated_at = now()
                 WHERE id = :id AND status = 'RUNNING' AND lease_owner = :owner
                RETURNING status
                """
            ),
            {
                "terminal": terminal,
                "delay": f"{int(retry_after.total_seconds())} seconds",
                "error": sanitize_error(exc),
                "id": job.id,
                "owner": job.lease_owner,
            },
        ).scalar_one_or_none()
    return status or "LEASE_LOST"


def read_job(engine: Engine, tenant_id: uuid.UUID, job_id: uuid.UUID) -> dict[str, Any] | None:
    """Tenant-bound read used by API status endpoints and tests."""
    with TenantSession(engine, scope=TenantContext(tenant_id)) as session, session.begin():
        row = (
            session.execute(
                sa.text(
                    "SELECT id, status, attempts, max_attempts, last_error, result, kind, payload "
                    "FROM job_queue WHERE id = :id"
                ),
                {"id": job_id},
            )
            .mappings()
            .one_or_none()
        )
    return dict(row) if row else None


def _json(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))
