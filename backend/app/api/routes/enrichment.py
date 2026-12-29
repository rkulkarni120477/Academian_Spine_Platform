"""Enrichment and credential endpoints. Every route depends on ``Principal_`` (deny by default).

- Enrichment requests only queue a run. A worker runs it and writes a new DRAFT version. Nothing
  here approves or publishes.
- Credential proposals are PROPOSED records. The route reads only the URLs the caller typed and
  never calls a model. Approval is not exposed here.
"""

from __future__ import annotations

import json
import uuid
from typing import NoReturn

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import DbSession, Principal_
from app.services.credentials import service as credentials
from app.services.credentials.models import CredentialProposal
from app.services.enrichment import service as enrichment
from app.services.enrichment.models import EnrichmentRun
from app.services.spine.authoring import (
    ConflictError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
    SpineError,
)

router = APIRouter(tags=["enrichment"])


def _http(exc: SpineError) -> NoReturn:
    mapping: dict[type[SpineError], int] = {
        NotFoundError: status.HTTP_404_NOT_FOUND,
        ForbiddenError: status.HTTP_403_FORBIDDEN,
        ConflictError: status.HTTP_409_CONFLICT,
        InvalidInputError: status.HTTP_422_UNPROCESSABLE_ENTITY,
    }
    code = mapping.get(type(exc), status.HTTP_400_BAD_REQUEST)
    raise HTTPException(status_code=code, detail=str(exc)) from exc


class BindingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    catalog_version_id: uuid.UUID
    field: str = Field(min_length=1, max_length=64)


class EnrichmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_version_id: uuid.UUID
    bindings: list[BindingIn] = Field(min_length=1, max_length=8)


class EnrichmentRunOut(BaseModel):
    id: uuid.UUID
    spine_id: uuid.UUID
    source_version_id: uuid.UUID
    result_version_id: uuid.UUID | None
    status: str
    error_code: str | None


def _run_out(run: EnrichmentRun) -> EnrichmentRunOut:
    return EnrichmentRunOut(
        id=run.id,
        spine_id=run.spine_id,
        source_version_id=run.source_version_id,
        result_version_id=run.result_version_id,
        status=str(run.status),
        error_code=run.error_code,
    )


class CredentialRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    credential_name: str = Field(min_length=1, max_length=255)
    urls: list[str] = Field(default_factory=list, max_length=4)


class CredentialProposalOut(BaseModel):
    id: uuid.UUID
    spine_id: uuid.UUID
    credential_name: str
    source_url: str
    status: str
    items: list[dict[str, str]]
    problems: list[str]


def _proposal_out(proposal: CredentialProposal) -> CredentialProposalOut:
    items: list[dict[str, str]] = json.loads(proposal.items_json)
    return CredentialProposalOut(
        id=proposal.id,
        spine_id=proposal.spine_id,
        credential_name=proposal.credential_name,
        source_url=proposal.source_url,
        status=proposal.status,
        items=items,
        problems=[line for line in proposal.problems.split("\n") if line],
    )


@router.post(
    "/api/v1/spines/{spine_id}/enrichment-runs",
    response_model=EnrichmentRunOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def request_enrichment(
    spine_id: uuid.UUID, body: EnrichmentRequest, principal: Principal_, db: DbSession
) -> EnrichmentRunOut:
    bindings = [b.model_dump(mode="json") for b in body.bindings]
    try:
        run = enrichment.request_run(db, principal, spine_id, body.source_version_id, bindings)
    except SpineError as exc:
        _http(exc)
    return _run_out(run)


@router.get("/api/v1/enrichment-runs/{run_id}", response_model=EnrichmentRunOut)
def read_enrichment(run_id: uuid.UUID, principal: Principal_, db: DbSession) -> EnrichmentRunOut:
    try:
        run = enrichment.get_run(db, principal, run_id)
    except SpineError as exc:
        _http(exc)
    return _run_out(run)


@router.post(
    "/api/v1/spines/{spine_id}/credential-proposals",
    response_model=CredentialProposalOut,
    status_code=status.HTTP_201_CREATED,
)
def propose_credential(
    spine_id: uuid.UUID, body: CredentialRequest, principal: Principal_, db: DbSession
) -> CredentialProposalOut:
    try:
        proposal = credentials.propose(db, principal, spine_id, body.credential_name, body.urls)
    except SpineError as exc:
        _http(exc)
    return _proposal_out(proposal)


@router.get("/api/v1/credential-proposals/{proposal_id}", response_model=CredentialProposalOut)
def read_credential_proposal(
    proposal_id: uuid.UUID, principal: Principal_, db: DbSession
) -> CredentialProposalOut:
    try:
        proposal = credentials.get_proposal(db, principal, proposal_id)
    except SpineError as exc:
        _http(exc)
    return _proposal_out(proposal)
