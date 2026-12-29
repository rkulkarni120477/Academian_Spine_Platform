"""Generation job endpoints. Every route depends on ``Principal_`` (deny by default).

Requesting a job only queues it. The worker process runs it. Results are DRAFT versions;
approval and publish stay on the review routes and remain human actions.
"""

from __future__ import annotations

import uuid
from typing import NoReturn

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict

from app.api.deps import DbSession, Principal_
from app.services.generation import jobs
from app.services.generation.models import GenerationJob
from app.services.spine.authoring import (
    ConflictError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
    SpineError,
)

router = APIRouter(tags=["generation"])


def _http(exc: SpineError) -> NoReturn:
    mapping: dict[type[SpineError], int] = {
        NotFoundError: status.HTTP_404_NOT_FOUND,
        ForbiddenError: status.HTTP_403_FORBIDDEN,
        ConflictError: status.HTTP_409_CONFLICT,
        InvalidInputError: status.HTTP_422_UNPROCESSABLE_ENTITY,
    }
    code = mapping.get(type(exc), status.HTTP_400_BAD_REQUEST)
    raise HTTPException(status_code=code, detail=str(exc)) from exc


class GenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    library_source_id: uuid.UUID


class JobOut(BaseModel):
    id: uuid.UUID
    spine_id: uuid.UUID
    library_source_id: uuid.UUID
    status: str
    result_version_id: uuid.UUID | None
    error_code: str | None


def _out(job: GenerationJob) -> JobOut:
    return JobOut(
        id=job.id,
        spine_id=job.spine_id,
        library_source_id=job.library_source_id,
        status=str(job.status),
        result_version_id=job.result_version_id,
        error_code=job.error_code,
    )


@router.post(
    "/api/v1/spines/{spine_id}/generation-jobs",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def request_generation(
    spine_id: uuid.UUID, body: GenerationRequest, principal: Principal_, db: DbSession
) -> JobOut:
    try:
        job = jobs.request_job(db, principal, spine_id, body.library_source_id)
    except SpineError as exc:
        _http(exc)
    return _out(job)


@router.get("/api/v1/generation-jobs/{job_id}", response_model=JobOut)
def read_generation(job_id: uuid.UUID, principal: Principal_, db: DbSession) -> JobOut:
    try:
        job = jobs.get_job(db, principal, job_id)
    except SpineError as exc:
        _http(exc)
    return _out(job)
