"""Spine authoring endpoints. Every route needs an authenticated principal in the tenant."""

from __future__ import annotations

import uuid
from typing import Annotated, NoReturn

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import DbSession, Principal_
from app.db.models import Spine, SpineVersion
from app.services.directory import spine_status
from app.services.export import national
from app.services.identity import Principal
from app.services.spine import authoring, review
from app.services.spine.authoring import (
    ConflictError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
    RowView,
    SpineError,
)
from app.services.spine.contract import CSV_HEADER

router = APIRouter(prefix="/api/v1/spines", tags=["spines"])

FieldValues = Annotated[dict[str, str], Field(max_length=len(CSV_HEADER))]


def _http(exc: SpineError) -> NoReturn:
    mapping: dict[type[SpineError], int] = {
        NotFoundError: status.HTTP_404_NOT_FOUND,
        ForbiddenError: status.HTTP_403_FORBIDDEN,
        ConflictError: status.HTTP_409_CONFLICT,
        InvalidInputError: 422,
    }
    code = mapping.get(type(exc), status.HTTP_400_BAD_REQUEST)
    # Messages are fixed, safe strings written by the service layer.
    raise HTTPException(status_code=code, detail=str(exc)) from exc


class CreateSpineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=255)


class SpineOut(BaseModel):
    id: uuid.UUID
    title: str
    created_by: uuid.UUID


class SpineListOut(SpineOut):
    latest_status: str | None


class VersionOut(BaseModel):
    id: uuid.UUID
    spine_id: uuid.UUID
    version_number: int
    status: str
    parent_version_id: uuid.UUID | None


class RowOut(BaseModel):
    id: uuid.UUID
    position: int
    content_revision: int
    fields: dict[str, str]

    @classmethod
    def from_view(cls, view: RowView) -> RowOut:
        return cls(
            id=view.id,
            position=view.position,
            content_revision=view.content_revision,
            fields=view.fields,
        )


class AddRowRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fields: FieldValues


class UpdateRowRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content_revision: int = Field(ge=1)
    fields: FieldValues


class ValidationOut(BaseModel):
    row_count: int
    total_hours: int
    simulation_lab_count: int
    passed: bool
    warnings: list[str]


def _version_out(version: SpineVersion) -> VersionOut:
    return VersionOut(
        id=version.id,
        spine_id=version.spine_id,
        version_number=version.version_number,
        status=version.status.value,
        parent_version_id=version.parent_version_id,
    )


@router.post("", status_code=status.HTTP_201_CREATED, response_model=SpineOut)
def create_spine(body: CreateSpineRequest, principal: Principal_, db: DbSession) -> SpineOut:
    try:
        spine, _ = authoring.create_spine(db, principal, body.title)
    except SpineError as exc:
        _http(exc)
    return SpineOut(id=spine.id, title=spine.title, created_by=spine.created_by)


@router.get("", response_model=list[SpineListOut])
def list_spines(principal: Principal_, db: DbSession) -> list[SpineListOut]:
    try:
        spines = authoring.list_spines(db, principal)
    except SpineError as exc:
        _http(exc)
    statuses = spine_status.latest_statuses(db, principal, [s.id for s in spines])
    return [
        SpineListOut(
            id=s.id,
            title=s.title,
            created_by=s.created_by,
            latest_status=str(statuses[s.id]) if s.id in statuses else None,
        )
        for s in spines
    ]


@router.get("/{spine_id}", response_model=SpineOut)
def get_spine(spine_id: uuid.UUID, principal: Principal_, db: DbSession) -> SpineOut:
    try:
        spine = authoring.get_spine(db, principal, spine_id)
    except SpineError as exc:
        _http(exc)
    return SpineOut(id=spine.id, title=spine.title, created_by=spine.created_by)


@router.get("/{spine_id}/versions", response_model=list[VersionOut])
def list_versions(spine_id: uuid.UUID, principal: Principal_, db: DbSession) -> list[VersionOut]:
    try:
        spine = authoring.get_spine(db, principal, spine_id)
        versions = authoring.list_versions(db, principal, spine)
    except SpineError as exc:
        _http(exc)
    return [_version_out(v) for v in versions]


@router.post(
    "/{spine_id}/versions/{version_id}/clone",
    status_code=status.HTTP_201_CREATED,
    response_model=VersionOut,
)
def clone_version(
    spine_id: uuid.UUID, version_id: uuid.UUID, principal: Principal_, db: DbSession
) -> VersionOut:
    try:
        spine = authoring.get_spine(db, principal, spine_id)
        source = authoring.get_version(db, principal, spine, version_id)
        clone = authoring.clone_version(db, principal, spine, source)
    except SpineError as exc:
        _http(exc)
    return _version_out(clone)


@router.get("/{spine_id}/versions/{version_id}/rows", response_model=list[RowOut])
def list_rows(
    spine_id: uuid.UUID, version_id: uuid.UUID, principal: Principal_, db: DbSession
) -> list[RowOut]:
    try:
        spine = authoring.get_spine(db, principal, spine_id)
        version = authoring.get_version(db, principal, spine, version_id)
        rows = authoring.list_rows(db, principal, version)
    except SpineError as exc:
        _http(exc)
    return [RowOut.from_view(r) for r in rows]


@router.post(
    "/{spine_id}/versions/{version_id}/rows",
    status_code=status.HTTP_201_CREATED,
    response_model=RowOut,
)
def add_row(
    spine_id: uuid.UUID,
    version_id: uuid.UUID,
    body: AddRowRequest,
    principal: Principal_,
    db: DbSession,
) -> RowOut:
    try:
        spine = authoring.get_spine(db, principal, spine_id)
        version = authoring.get_version(db, principal, spine, version_id)
        row = authoring.add_row(db, principal, spine, version, body.fields)
    except SpineError as exc:
        _http(exc)
    return RowOut.from_view(row)


@router.patch(
    "/{spine_id}/versions/{version_id}/rows/{row_id}",
    response_model=RowOut,
)
def update_row(
    spine_id: uuid.UUID,
    version_id: uuid.UUID,
    row_id: uuid.UUID,
    body: UpdateRowRequest,
    principal: Principal_,
    db: DbSession,
) -> RowOut:
    try:
        spine = authoring.get_spine(db, principal, spine_id)
        version = authoring.get_version(db, principal, spine, version_id)
        row = authoring.update_row(
            db,
            principal,
            spine,
            version,
            row_id,
            expected_revision=body.content_revision,
            changes=body.fields,
        )
    except SpineError as exc:
        _http(exc)
    return RowOut.from_view(row)


@router.get("/{spine_id}/versions/{version_id}/validation", response_model=ValidationOut)
def validate(
    spine_id: uuid.UUID, version_id: uuid.UUID, principal: Principal_, db: DbSession
) -> ValidationOut:
    try:
        spine = authoring.get_spine(db, principal, spine_id)
        version = authoring.get_version(db, principal, spine, version_id)
        report = authoring.validate_version(db, principal, version)
    except SpineError as exc:
        _http(exc)
    return ValidationOut(
        row_count=report.row_count,
        total_hours=report.total_hours,
        simulation_lab_count=report.simulation_lab_count,
        passed=report.passed,
        warnings=report.warnings,
    )


class AssignSmeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sme_user_id: uuid.UUID


class CommentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    comment: str = Field(min_length=1, max_length=2000)


class AuditOut(BaseModel):
    action: str
    actor: str
    detail: str
    created_at: str


def _load(
    db: DbSession, principal: Principal_, spine_id: uuid.UUID, version_id: uuid.UUID
) -> tuple[Spine, SpineVersion]:
    spine = authoring.get_spine(db, principal, spine_id)
    version = authoring.get_version(db, principal, spine, version_id)
    return spine, version


@router.post("/{spine_id}/versions/{version_id}/assign-sme", response_model=VersionOut)
def assign_sme(
    spine_id: uuid.UUID,
    version_id: uuid.UUID,
    body: AssignSmeRequest,
    principal: Principal_,
    db: DbSession,
) -> VersionOut:
    try:
        spine, version = _load(db, principal, spine_id, version_id)
        version = review.assign_sme(db, principal, spine, version, body.sme_user_id)
    except SpineError as exc:
        _http(exc)
    return _version_out(version)


@router.post("/{spine_id}/versions/{version_id}/submit", response_model=VersionOut)
def submit(
    spine_id: uuid.UUID, version_id: uuid.UUID, principal: Principal_, db: DbSession
) -> VersionOut:
    try:
        spine, version = _load(db, principal, spine_id, version_id)
        version = review.submit_for_review(db, principal, spine, version)
    except SpineError as exc:
        _http(exc)
    return _version_out(version)


@router.post("/{spine_id}/versions/{version_id}/request-changes", response_model=VersionOut)
def request_changes(
    spine_id: uuid.UUID,
    version_id: uuid.UUID,
    body: CommentRequest,
    principal: Principal_,
    db: DbSession,
) -> VersionOut:
    try:
        _, version = _load(db, principal, spine_id, version_id)
        version = review.request_changes(db, principal, version, body.comment)
    except SpineError as exc:
        _http(exc)
    return _version_out(version)


@router.post("/{spine_id}/versions/{version_id}/approve", response_model=VersionOut)
def approve(
    spine_id: uuid.UUID, version_id: uuid.UUID, principal: Principal_, db: DbSession
) -> VersionOut:
    try:
        _, version = _load(db, principal, spine_id, version_id)
        version = review.approve(db, principal, version)
    except SpineError as exc:
        _http(exc)
    return _version_out(version)


@router.post("/{spine_id}/versions/{version_id}/publish", response_model=VersionOut)
def publish(
    spine_id: uuid.UUID, version_id: uuid.UUID, principal: Principal_, db: DbSession
) -> VersionOut:
    try:
        spine, version = _load(db, principal, spine_id, version_id)
        version = review.publish(db, principal, spine, version)
    except SpineError as exc:
        _http(exc)
    return _version_out(version)


@router.get("/{spine_id}/versions/{version_id}/audit", response_model=list[AuditOut])
def audit(
    spine_id: uuid.UUID, version_id: uuid.UUID, principal: Principal_, db: DbSession
) -> list[AuditOut]:
    try:
        _, version = _load(db, principal, spine_id, version_id)
        events = review.list_audit(db, principal, version)
    except SpineError as exc:
        _http(exc)
    return [AuditOut(**e) for e in events]


def _load_spine(db: Session, principal: Principal, spine_id: uuid.UUID) -> Spine:
    return authoring.get_spine(db, principal, spine_id)


@router.get("/{spine_id}/versions/{version_id}/export/{fmt}")
def export_version(
    spine_id: uuid.UUID, version_id: uuid.UUID, fmt: str, principal: Principal_, db: DbSession
) -> Response:
    if fmt not in ("csv", "xlsx"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not found")
    try:
        spine, version = _load(db, principal, spine_id, version_id)
        if fmt == "csv":
            body = national.build_csv(db, principal, spine, version)
            media = national.CSV_MEDIA_TYPE
        else:
            body = national.build_xlsx(db, principal, spine, version)
            media = national.XLSX_MEDIA_TYPE
    except SpineError as exc:
        _http(exc)
    filename = f"spine-{spine.id}-v{version.version_number}.{fmt}"
    return Response(
        content=body,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
