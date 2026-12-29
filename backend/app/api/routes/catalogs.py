"""Catalog routes. Reads need any authenticated member; imports and activation need ADMIN."""

from __future__ import annotations

import uuid
from typing import Annotated, NoReturn

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import DbSession, Principal_, require_roles
from app.db.models import MembershipRole
from app.services.catalog import service
from app.services.usmo.models import CatalogVersion

router = APIRouter(tags=["catalogs"])
AdminPrincipal = Annotated[object, Depends(require_roles(MembershipRole.ADMIN))]


class CatalogImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    catalog_key: str = Field(min_length=2, max_length=120)
    version_label: str = Field(min_length=1, max_length=120)
    format: str = Field(pattern="^(csv|jsonl)$")
    content: str = Field(min_length=1, max_length=1_048_576)


class CatalogVersionOut(BaseModel):
    id: uuid.UUID
    catalog_key: str
    version_label: str
    status: str


def _out(v: CatalogVersion) -> CatalogVersionOut:
    return CatalogVersionOut(
        id=v.id, catalog_key=v.catalog_key, version_label=v.version_label, status=v.status
    )


def _fail(exc: service.CatalogError) -> NoReturn:
    code = (
        status.HTTP_404_NOT_FOUND
        if isinstance(exc, service.CatalogNotFound)
        else status.HTTP_422_UNPROCESSABLE_ENTITY
    )
    raise HTTPException(status_code=code, detail=str(exc)) from exc


@router.get("/api/v1/catalogs/versions", response_model=list[CatalogVersionOut])
def list_versions(principal: Principal_, db: DbSession) -> list[CatalogVersionOut]:
    return [_out(v) for v in service.list_catalog_versions(db, principal.tenant.id)]


@router.post(
    "/api/v1/catalogs/versions/import",
    status_code=status.HTTP_201_CREATED,
    response_model=CatalogVersionOut,
)
def import_version(
    body: CatalogImportRequest, principal: Principal_, db: DbSession, _admin: AdminPrincipal
) -> CatalogVersionOut:
    try:
        version = service.import_catalog_version(
            db,
            principal.tenant.id,
            principal.user.id,
            body.catalog_key,
            body.version_label,
            body.format,
            body.content,
        )
    except service.CatalogError as exc:
        _fail(exc)
    db.commit()
    return _out(version)


@router.post("/api/v1/catalogs/versions/{version_id}/activate", response_model=CatalogVersionOut)
def activate_version(
    version_id: uuid.UUID, principal: Principal_, db: DbSession, _admin: AdminPrincipal
) -> CatalogVersionOut:
    try:
        version = service.activate_catalog_version(db, principal.tenant.id, version_id)
    except service.CatalogError as exc:
        _fail(exc)
    db.commit()
    return _out(version)
