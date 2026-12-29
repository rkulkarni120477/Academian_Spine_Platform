"""USMO registry routes. Reads need any authenticated member; imports need ADMIN."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal, NoReturn

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import DbSession, Principal_, require_roles
from app.db.models import MembershipRole
from app.services.identity import Principal
from app.services.taxonomy import service as taxonomy
from app.services.usmo import concepts, registry
from app.services.usmo.models import Alignment, Concept, UsmoEntry

router = APIRouter(tags=["usmo"])
AdminPrincipal = Annotated[object, Depends(require_roles(MembershipRole.ADMIN))]
WriterPrincipal = Annotated[
    Principal, Depends(require_roles(MembershipRole.CREATOR, MembershipRole.ADMIN))
]
ReviewerPrincipal = Annotated[
    Principal, Depends(require_roles(MembershipRole.SME_REVIEWER, MembershipRole.ADMIN))
]


def _reject_mcp_credentials(request: Request) -> None:
    """Agent credentials can never propose-and-approve authority records."""
    if request.headers.get("authorization", "").lower().startswith("bearer mcp_"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")


class ImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: str = Field(pattern="^(csv|jsonl)$")
    content: str = Field(min_length=1, max_length=1_048_576)


class UsmoEntryOut(BaseModel):
    id: uuid.UUID
    usmo_id: str
    title: str
    description: str
    k12_subject_code: str | None


def _out(entry: UsmoEntry) -> UsmoEntryOut:
    return UsmoEntryOut(
        id=entry.id,
        usmo_id=entry.usmo_id,
        title=entry.title,
        description=entry.description,
        k12_subject_code=entry.k12_subject_code,
    )


def _fail(exc: Exception) -> NoReturn:
    code = (
        status.HTTP_404_NOT_FOUND
        if isinstance(exc, (concepts.AuthorityNotFound))
        else status.HTTP_403_FORBIDDEN
        if isinstance(exc, concepts.AuthorityForbidden)
        else status.HTTP_422_UNPROCESSABLE_ENTITY
    )
    raise HTTPException(status_code=code, detail=str(exc)) from exc


class TaxonomyImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    taxonomy_type: str = Field(min_length=1, max_length=60)
    format: str = Field(pattern="^(csv|jsonl)$")
    content: str = Field(min_length=1, max_length=1_048_576)


class TaxonomyNodeOut(BaseModel):
    taxonomy_type: str
    code: str
    name: str
    is_active: bool


class ConceptProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    spine_row_id: uuid.UUID
    usmo_entry_id: uuid.UUID
    label: str = Field(min_length=1, max_length=500)


class ConceptOut(BaseModel):
    id: uuid.UUID
    spine_row_id: uuid.UUID | None
    usmo_entry_id: uuid.UUID | None
    label: str
    status: str


class AlignmentProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    concept_id: uuid.UUID
    catalog_item_id: uuid.UUID
    alignment_type: str = Field(min_length=1, max_length=40)
    rationale: str = Field(default="", max_length=2000)


class AlignmentOut(BaseModel):
    id: uuid.UUID
    concept_id: uuid.UUID
    catalog_item_id: uuid.UUID
    alignment_type: str
    status: str


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["APPROVE", "REJECT"]


def _concept_out(c: Concept) -> ConceptOut:
    return ConceptOut(
        id=c.id,
        spine_row_id=c.spine_row_id,
        usmo_entry_id=c.usmo_entry_id,
        label=c.label,
        status=c.status,
    )


def _alignment_out(a: Alignment) -> AlignmentOut:
    return AlignmentOut(
        id=a.id,
        concept_id=a.concept_id,
        catalog_item_id=a.catalog_item_id,
        alignment_type=a.alignment_type,
        status=a.status,
    )


@router.get("/api/v1/usmo/entries", response_model=list[UsmoEntryOut])
def list_entries(principal: Principal_, db: DbSession) -> list[UsmoEntryOut]:
    return [_out(e) for e in registry.list_usmo_entries(db, principal.tenant.id)]


@router.post(
    "/api/v1/usmo/entries/import",
    status_code=status.HTTP_201_CREATED,
    response_model=list[UsmoEntryOut],
)
def import_entries(
    body: ImportRequest, principal: Principal_, db: DbSession, _admin: AdminPrincipal
) -> list[UsmoEntryOut]:
    try:
        entries = registry.import_usmo_entries(
            db, principal.tenant.id, principal.user.id, body.format, body.content
        )
    except registry.UsmoError as exc:
        _fail(exc)
    db.commit()
    return [_out(e) for e in entries]


@router.post(
    "/api/v1/usmo/taxonomy/import",
    status_code=status.HTTP_201_CREATED,
    response_model=list[TaxonomyNodeOut],
)
def import_taxonomy(
    body: TaxonomyImportRequest, principal: Principal_, db: DbSession, _admin: AdminPrincipal
) -> list[TaxonomyNodeOut]:
    try:
        nodes = taxonomy.import_taxonomy_nodes(
            db, principal.tenant.id, body.taxonomy_type, body.format, body.content
        )
    except taxonomy.TaxonomyError as exc:
        _fail(exc)
    db.commit()
    return [
        TaxonomyNodeOut(
            taxonomy_type=n.taxonomy_type, code=n.code, name=n.name, is_active=n.is_active
        )
        for n in nodes
    ]


@router.post(
    "/api/v1/usmo/concepts",
    status_code=status.HTTP_201_CREATED,
    response_model=ConceptOut,
    dependencies=[Depends(_reject_mcp_credentials)],
)
def propose_concept(body: ConceptProposal, principal: WriterPrincipal, db: DbSession) -> ConceptOut:
    try:
        concept = concepts.propose_concept(
            db, principal, body.spine_row_id, body.usmo_entry_id, body.label
        )
    except concepts.AuthorityError as exc:
        _fail(exc)
    db.commit()
    return _concept_out(concept)


@router.post(
    "/api/v1/usmo/concepts/{concept_id}/decision",
    response_model=ConceptOut,
    dependencies=[Depends(_reject_mcp_credentials)],
)
def decide_concept(
    concept_id: uuid.UUID, body: DecisionRequest, principal: ReviewerPrincipal, db: DbSession
) -> ConceptOut:
    try:
        concept = concepts.review_concept(db, principal, concept_id, body.decision)
    except concepts.AuthorityError as exc:
        _fail(exc)
    db.commit()
    return _concept_out(concept)


@router.post(
    "/api/v1/usmo/alignments",
    status_code=status.HTTP_201_CREATED,
    response_model=AlignmentOut,
    dependencies=[Depends(_reject_mcp_credentials)],
)
def propose_alignment(
    body: AlignmentProposal, principal: WriterPrincipal, db: DbSession
) -> AlignmentOut:
    try:
        alignment = concepts.propose_alignment(
            db,
            principal,
            body.concept_id,
            body.catalog_item_id,
            body.alignment_type,
            body.rationale,
        )
    except concepts.AuthorityError as exc:
        _fail(exc)
    db.commit()
    return _alignment_out(alignment)


@router.post(
    "/api/v1/usmo/alignments/{alignment_id}/decision",
    response_model=AlignmentOut,
    dependencies=[Depends(_reject_mcp_credentials)],
)
def decide_alignment(
    alignment_id: uuid.UUID, body: DecisionRequest, principal: ReviewerPrincipal, db: DbSession
) -> AlignmentOut:
    try:
        alignment = concepts.review_alignment(db, principal, alignment_id, body.decision)
    except concepts.AuthorityError as exc:
        _fail(exc)
    db.commit()
    return _alignment_out(alignment)
