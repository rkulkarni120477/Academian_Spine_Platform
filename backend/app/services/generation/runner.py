"""Run one queued generation job and persist the result as a DRAFT Spine version.

Guarantees:

- Creates a NEW version. Existing versions are never read for update or modified, so APPROVED
  and PUBLISHED content is untouched and nothing approved is discarded.
- The version is written as GENERATING while rows are inserted, then set to DRAFT. No code path
  here sets IN_REVIEW, APPROVED, or PUBLISHED. Approval and publish stay human actions.
- Failures store a fixed error code only. Provider and stack text are not persisted.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.generation_graph import run_generation
from app.core.config import get_settings
from app.db.models import AuditEvent, Spine, SpineRow, SpineVersion, VersionStatus
from app.db.session import set_tenant_context
from app.services.generation.jobs import load_source
from app.services.generation.models import GenerationJob, JobStatus
from app.services.llm.provider import ChatProvider
from app.services.spine.contract import FIELD_TO_HEADER

logger = logging.getLogger(__name__)


def _audit(db: Session, job: GenerationJob, action: str, detail: str) -> None:
    db.add(
        AuditEvent(
            id=uuid.uuid4(),
            tenant_id=job.tenant_id,
            actor_user_id=job.requested_by,
            action=action,
            entity_type="generation_job",
            entity_id=job.id,
            detail=detail,
        )
    )


def _fail(db: Session, job: GenerationJob, code: str) -> GenerationJob:
    job.status = JobStatus.FAILED
    job.error_code = code
    job.finished_at = datetime.now(UTC)
    _audit(db, job, "generation_failed", code)
    db.commit()
    return job


def run_job(db: Session, job_id: uuid.UUID, provider: ChatProvider) -> GenerationJob:
    """Execute a queued job. A job that is not QUEUED is returned unchanged (idempotent)."""
    job = db.scalar(select(GenerationJob).where(GenerationJob.id == job_id).with_for_update())
    if job is None:
        raise LookupError("job not found")
    set_tenant_context(db, job.tenant_id)
    if job.status != JobStatus.QUEUED:
        db.rollback()
        return job

    job.status = JobStatus.RUNNING
    job.started_at = datetime.now(UTC)
    job.step = "draft"
    db.commit()
    # Commit ends the transaction-scoped tenant setting; bind it again for the rest of the run.
    set_tenant_context(db, job.tenant_id)

    source = load_source(db, job)
    spine = db.scalar(select(Spine).where(Spine.id == job.spine_id))
    if source is None or spine is None:
        return _fail(db, job, "inputs_missing")

    max_rows = get_settings().generation_max_rows
    try:
        # A checkpointed reply from an earlier attempt is validated without a new model call.
        state = run_generation(
            provider, source.content, max_rows=max_rows, raw_output=job.checkpoint_json
        )
    except Exception as exc:
        logger.warning("generation graph failed: %s", type(exc).__name__)
        return _fail(db, job, "generation_error")

    # Checkpoint the raw reply before validation outcomes are final, so a retry can reuse it.
    raw_reply = state.get("raw_output")
    if raw_reply:
        job.checkpoint_json = raw_reply
    job.step = "persist"
    db.commit()
    set_tenant_context(db, job.tenant_id)

    rows = state.get("rows", [])
    if not rows:
        return _fail(db, job, "no_valid_rows")

    # Serialize version numbering per Spine, as clone_version does.
    db.execute(select(Spine.id).where(Spine.id == spine.id).with_for_update())
    next_number = db.scalar(
        select(func.coalesce(func.max(SpineVersion.version_number), 0)).where(
            SpineVersion.spine_id == spine.id
        )
    )
    parent_id = db.scalar(
        select(SpineVersion.id)
        .where(SpineVersion.spine_id == spine.id)
        .order_by(SpineVersion.version_number.desc())
        .limit(1)
    )
    version = SpineVersion(
        id=uuid.uuid4(),
        tenant_id=job.tenant_id,
        spine_id=spine.id,
        version_number=int(next_number or 0) + 1,
        status=VersionStatus.GENERATING,
        parent_version_id=parent_id,
        created_by=job.requested_by,
    )
    db.add(version)
    db.flush()

    for position, row in enumerate(rows, start=1):
        values = {name: row.get(name, "") for name in FIELD_TO_HEADER}
        db.add(
            SpineRow(
                id=uuid.uuid4(),
                tenant_id=job.tenant_id,
                version_id=version.id,
                position=position,
                content_revision=1,
                **values,
            )
        )
    version.status = VersionStatus.DRAFT
    job.status = JobStatus.SUCCEEDED
    job.result_version_id = version.id
    job.finished_at = datetime.now(UTC)
    _audit(db, job, "generation_succeeded", f"rows={len(rows)}")
    db.commit()
    return job
