"""Generation job lifecycle: enqueue (requests), claim and run (worker), and read.

Authorization is the existing Spine rule: only the owning CREATOR or an ADMIN may request
generation for a Spine. Generation writes new DRAFT versions only (see ``runner``).
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import AuditEvent, LibrarySource, MembershipRole
from app.db.session import set_tenant_context
from app.services.generation.models import GenerationJob, JobStatus
from app.services.identity import Principal
from app.services.sources import library
from app.services.spine import authoring
from app.services.spine.authoring import InvalidInputError, NotFoundError


def request_job(
    db: Session, principal: Principal, spine_id: uuid.UUID, library_source_id: uuid.UUID
) -> GenerationJob:
    set_tenant_context(db, principal.tenant.id)
    spine = authoring.get_spine(db, principal, spine_id)
    authoring.require_writer(principal, spine)
    source = library.get_library_source(db, principal, library_source_id)
    if len(source.content) > get_settings().generation_max_source_chars:
        raise InvalidInputError("source is too large for generation")

    job = GenerationJob(
        id=uuid.uuid4(),
        tenant_id=principal.tenant.id,
        spine_id=spine.id,
        library_source_id=source.id,
        requested_by=principal.user.id,
        status=JobStatus.QUEUED,
    )
    db.add(job)
    db.add(
        AuditEvent(
            id=uuid.uuid4(),
            tenant_id=principal.tenant.id,
            actor_user_id=principal.user.id,
            action="generation_request",
            entity_type="generation_job",
            entity_id=job.id,
            detail="queued",
        )
    )
    db.commit()
    return job


def get_job(db: Session, principal: Principal, job_id: uuid.UUID) -> GenerationJob:
    set_tenant_context(db, principal.tenant.id)
    authoring.require_reader(principal)
    job = db.scalar(select(GenerationJob).where(GenerationJob.id == job_id))
    if job is None:
        raise NotFoundError("not found")
    # A job is visible to its requester and to admins; other writers and viewers cannot see it.
    if job.requested_by != principal.user.id and principal.membership.role != MembershipRole.ADMIN:
        raise NotFoundError("not found")
    return job


def load_source(db: Session, job: GenerationJob) -> LibrarySource | None:
    return db.scalar(select(LibrarySource).where(LibrarySource.id == job.library_source_id))
