"""Explicitly authorized API with Cognito identities and tenant-scoped roles."""

import json
import os
import uuid
from contextlib import asynccontextmanager
from threading import RLock
from types import SimpleNamespace
from typing import Literal

import sqlalchemy as sa
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from spine_platform.agents import apply as spine_apply
from spine_platform.agents import approvals as spine_approvals
from spine_platform.auth.config import AuthConfig
from spine_platform.admin import members as spine_members
from spine_platform.admin.members import AdminError
from spine_platform.auth import database as spine_identity
from spine_platform.auth.database import (
    TENANT_ROLES,
    DatabaseAuthenticator,
    database_enabled,
    primary_role,
)
from spine_platform.auth.permissions import KNOWN
from spine_platform.auth.service import AuthService, TenantDenied
from spine_platform.auth.tokens import IdentityUnavailable, InvalidIdentity, TokenVerifier
from spine_platform.catalogues import alignments as spine_alignments
from spine_platform.catalogues import service as spine_catalogues
from spine_platform.crosswalk import crosswalk_enabled
from spine_platform.db.session import engine_from_secret
from spine_platform.enrichment import service as spine_enrichment
from spine_platform.export import national_service as spine_national_export
from spine_platform.export.cre import service as spine_cre_export
from spine_platform.export.national import CSV_MEDIA_TYPE
from spine_platform.generation import service as spine_generation
from spine_platform.k12 import service as spine_k12
from spine_platform.mcp.server import MCPAuthError, MCPContext, build_mcp
from spine_platform.spines import authoring as spine_authoring
from spine_platform.spines import core as spine_core
from spine_platform.spines import crawl as spine_crawl
from spine_platform.spines import evidence as spine_evidence
from spine_platform.spines import library as spine_library
from spine_platform.spines import listing as spine_listing
from spine_platform.spines import reviews as spine_reviews
from spine_platform.spines import transitions as spine_transitions
from spine_platform.spines.core import CoreActor, CoreError
from spine_platform.spines.export_service import Actor as SpineActor
from spine_platform.spines.export_service import ExportError, export_national_csv
from spine_platform.taxonomy import service as spine_taxonomy
from spine_platform.usmo import concepts as spine_concepts
from spine_platform.usmo import registry as spine_usmo


def protected(capability="authenticated"):
    """A route must explicitly opt in; a valid token never unlocks unmarked routes."""
    if capability != "authenticated" and capability not in KNOWN:
        raise ValueError("Unknown route capability")

    def decorate(endpoint):
        endpoint.spine_capability = capability
        return endpoint

    return decorate


def fail(code, message, http_status):
    raise HTTPException(
        status_code=http_status,
        detail={"code": code, "message": message},
        headers={"WWW-Authenticate": "Bearer"} if http_status == 401 else None,
    )


LOCAL_LOGIN_PATH = "/api/v1/auth/local/login"
LOCAL_TENANTS_PATH = "/api/v1/auth/local/tenants"


def local_engine(request):
    """API-role engine for local development (SPINE_LOCAL_DATABASE_URL). Local mode only."""
    with request.app.state.auth_lock:
        if request.app.state.local_engine is None:
            request.app.state.local_engine = create_engine(
                os.environ["SPINE_LOCAL_DATABASE_URL"], pool_pre_ping=True, hide_parameters=True
            )
        return request.app.state.local_engine


def auth_service(request):
    if database_enabled(os.environ):
        with request.app.state.auth_lock:
            if request.app.state.auth_service is None:
                request.app.state.auth_service = DatabaseAuthenticator(local_engine(request))
            return request.app.state.auth_service
    # Cognito path: used only when SPINE_AUTH_PROVIDER=cognito (production, once enabled).
    with request.app.state.auth_lock:
        if request.app.state.auth_service is None:
            config = AuthConfig.from_environment()
            engine = engine_from_secret(
                os.environ["SPINE_DATABASE_SECRET_ARN"], os.environ["SPINE_DB_CA_FILE"]
            )
            request.app.state.auth_service = AuthService(config, TokenVerifier(config), engine)
            request.app.state.owns_auth_engine = True
        return request.app.state.auth_service


async def _json_body(request: Request) -> dict:
    try:
        body = json.loads(await request.body())
    except (ValueError, UnicodeDecodeError):
        fail("INVALID_REQUEST", "Request body must be JSON", 422)
    if not isinstance(body, dict):
        fail("INVALID_REQUEST", "Request body must be a JSON object", 422)
    return body


def _member_id(request: Request) -> uuid.UUID:
    try:
        return uuid.UUID(request.path_params["user_id"])
    except (ValueError, KeyError):
        fail("INVALID_REQUEST", "user_id must be a UUID", 422)


async def _run_admin(function, *args, **kwargs):
    try:
        return await run_in_threadpool(function, *args, **kwargs)
    except AdminError as exc:
        fail(exc.code, exc.message, exc.status)


@protected("admin.users.read")
async def admin_list_members(request: Request):
    items = await run_in_threadpool(
        spine_members.list_members, auth_service(request).engine, request.state.actor
    )
    return {"items": items}


@protected("admin.users.manage")
async def admin_create_member(request: Request):
    body = await _json_body(request)
    user_id = await _run_admin(
        spine_members.create_member,
        auth_service(request).engine,
        request.state.actor,
        email=body.get("email"),
        name=body.get("name"),
        password=body.get("password"),
        roles=body.get("roles"),
    )
    return {"user_id": user_id}


@protected("admin.users.manage")
async def admin_set_member_roles(request: Request):
    body = await _json_body(request)
    await _run_admin(
        spine_members.set_roles,
        auth_service(request).engine,
        request.state.actor,
        _member_id(request),
        body.get("roles"),
    )
    return {"status": "ok"}


@protected("admin.users.manage")
async def admin_set_member_active(request: Request):
    body = await _json_body(request)
    await _run_admin(
        spine_members.set_active,
        auth_service(request).engine,
        request.state.actor,
        _member_id(request),
        body.get("active"),
    )
    return {"status": "ok"}


@protected("admin.users.manage")
async def admin_set_member_password(request: Request):
    body = await _json_body(request)
    await _run_admin(
        spine_members.set_password,
        auth_service(request).engine,
        request.state.actor,
        _member_id(request),
        body.get("password"),
    )
    return {"status": "ok"}


async def health() -> dict[str, str]:
    """Public liveness only; never inspect data, credentials or tenant state."""
    return {"status": "ok"}


def authorize_request(request: Request) -> None:
    # Exact callable allow-list, not a path prefix that could expose future routes.
    if request.scope.get("endpoint") is health:
        return
    if request.scope.get("endpoint") is local_login:
        return  # the handler itself refuses unless local mode is enabled
    if request.scope.get("endpoint") is local_tenant_directory:
        return  # public in local mode only; the handler returns 404 otherwise
    capability = getattr(request.scope.get("endpoint"), "spine_capability", None)
    authorization = request.headers.getlist("authorization")
    if (
        capability is None
        or len(authorization) != 1
        or len(authorization[0].split()) != 2
        or authorization[0].split()[0].lower() != "bearer"
    ):
        fail("AUTH_REQUIRED", "Authentication required", status.HTTP_401_UNAUTHORIZED)
    if len(request.headers.getlist("host")) != 1 or len(request.headers.getlist("x-tenant-id")) > 1:
        fail("TENANT_DENIED", "Tenant access denied", 403)
    try:
        service = auth_service(request)
        actor, identity = service.authenticate(
            authorization[0].split()[1],
            host=request.headers["host"].lower(),
            tenant_header=request.headers.get("x-tenant-id"),
        )
    except InvalidIdentity:
        fail("INVALID_TOKEN", "Invalid access token", 401)
    except TenantDenied:
        fail("TENANT_DENIED", "Tenant access denied", 403)
    except (
        IdentityUnavailable,
        SQLAlchemyError,
        BotoCoreError,
        ClientError,
        KeyError,
        ValueError,
        RuntimeError,
        OSError,
    ):
        fail("AUTH_UNAVAILABLE", "Authentication service unavailable", 503)
    if capability != "authenticated" and capability not in actor.capabilities:
        fail("FORBIDDEN", "Not allowed to perform this action", 403)
    request.state.actor, request.state.identity = actor, identity


@protected()
def me(request: Request):
    actor = request.state.actor
    return {
        "user_id": str(actor.user_id),
        "email": actor.email,
        "name": actor.name,
        "role": actor.role,
        "roles": [role for role in TENANT_ROLES if role in actor.roles],
        "is_platform_admin": actor.is_platform_admin,
        "is_active": True,
    }


@protected()
def logout(request: Request):
    try:
        auth_service(request).logout(request.state.actor, request.state.identity)
    except (SQLAlchemyError, IdentityUnavailable):
        fail("AUTH_UNAVAILABLE", "Authentication service unavailable", 503)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@protected("spines.read")
def export_spine_national(request: Request, spine_id: uuid.UUID, format: str = Query(...)):
    """National 14-column export of a spine's current version. Only CSV is ported so far."""
    if format == "xlsx":
        fail("EXPORT_NOT_PORTED", "XLSX export is not yet ported", 409)
    if format != "csv":
        raise HTTPException(status_code=422, detail="format must be csv or xlsx")
    actor = request.state.actor
    try:
        result = export_national_csv(
            auth_service(request).engine,
            SpineActor(
                user_id=uuid.UUID(str(actor.user_id)),
                tenant_id=uuid.UUID(str(actor.tenant_id)),
                role=actor.role,
                roles=actor.roles,
            ),
            spine_id,
        )
    except ExportError as exc:
        fail(exc.code, exc.message, exc.status_code)
    return Response(
        content=result.content,
        media_type=CSV_MEDIA_TYPE,
        headers={
            "Content-Disposition": f'attachment; filename="{result.filename}"',
            "Cache-Control": "no-store",
        },
    )


class CreateSpineBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=255)


def _core_actor(request: Request) -> CoreActor:
    actor = request.state.actor
    return CoreActor(
        user_id=uuid.UUID(str(actor.user_id)),
        tenant_id=uuid.UUID(str(actor.tenant_id)),
        role=actor.role,
        roles=actor.roles,
    )


def _core_call(func, *args):
    try:
        return func(*args)
    except CoreError as exc:
        fail(exc.code, exc.message, exc.status_code)


@protected("spines.create")
def create_spine_route(request: Request, body: CreateSpineBody):
    engine = auth_service(request).engine
    created = _core_call(spine_core.create_spine, engine, _core_actor(request), body.title)
    return JSONResponse(jsonable_encoder(created), status_code=201)


@protected("spines.read")
def list_spines_route(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    cluster: str | None = Query(default=None),
    pathway: str | None = Query(default=None),
    sort: str = Query(default="newest"),
):
    engine = auth_service(request).engine
    page = _core_call(
        lambda: spine_listing.list_spines_page(
            engine,
            _core_actor(request),
            limit=limit,
            offset=offset,
            status=status_filter,
            q=q,
            cluster=cluster,
            pathway=pathway,
            sort=sort,
        )
    )
    return JSONResponse(jsonable_encoder(page))


@protected("spines.read")
def get_spine_route(request: Request, spine_id: uuid.UUID):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(_core_call(spine_core.get_spine, engine, _core_actor(request), spine_id))
    )


@protected("spines.read")
def list_versions_route(request: Request, spine_id: uuid.UUID):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(
            _core_call(spine_core.list_versions, engine, _core_actor(request), spine_id)
        )
    )


@protected("spines.read")
def list_rows_route(request: Request, spine_id: uuid.UUID, version_id: uuid.UUID):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(
            _core_call(spine_core.list_rows, engine, _core_actor(request), spine_id, version_id)
        )
    )


class AssignSmeBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sme_user_id: uuid.UUID


class RequestChangesBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    comment: str = Field(min_length=1, max_length=2000)


class ApproveBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    notes: str = Field(default="", max_length=2000)


class RowFields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fields: dict[str, str] = Field(default_factory=dict, max_length=14)


class UpdateRowBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=0)
    fields: dict[str, str] = Field(default_factory=dict, max_length=14)


@protected("spines.mutate_content")
def add_row_route(request: Request, spine_id: uuid.UUID, version_id: uuid.UUID, body: RowFields):
    engine = auth_service(request).engine
    created = _core_call(
        spine_authoring.add_row, engine, _core_actor(request), spine_id, version_id, body.fields
    )
    return JSONResponse(jsonable_encoder(created), status_code=201)


@protected("spines.mutate_content")
def update_row_route(
    request: Request,
    spine_id: uuid.UUID,
    version_id: uuid.UUID,
    row_id: uuid.UUID,
    body: UpdateRowBody,
):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(
            _core_call(
                spine_authoring.update_row,
                engine,
                _core_actor(request),
                spine_id,
                version_id,
                row_id,
                body.expected_revision,
                body.fields,
            )
        )
    )


@protected("spines.mutate_content")
def clone_version_route(request: Request, spine_id: uuid.UUID, version_id: uuid.UUID):
    engine = auth_service(request).engine
    cloned = _core_call(
        spine_authoring.clone_version, engine, _core_actor(request), spine_id, version_id
    )
    return JSONResponse(jsonable_encoder(cloned), status_code=201)


@protected("spines.validate")
def validate_version_route(request: Request, spine_id: uuid.UUID, version_id: uuid.UUID):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(
            _core_call(spine_authoring.validate, engine, _core_actor(request), spine_id, version_id)
        )
    )


@protected("spines.audit_read")
def list_audit_route(request: Request, spine_id: uuid.UUID, version_id: uuid.UUID):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(
            _core_call(
                spine_authoring.list_audit, engine, _core_actor(request), spine_id, version_id
            )
        )
    )


class TextSourceBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=262_144)


class UrlSourceBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=255)
    url: str = Field(min_length=8, max_length=2048)


class BindSourceBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    library_source_id: uuid.UUID


@protected("sources.mutate")
def create_text_source_route(request: Request, body: TextSourceBody):
    engine = auth_service(request).engine
    created = _core_call(
        spine_library.create_text_source, engine, _core_actor(request), body.title, body.content
    )
    return JSONResponse(jsonable_encoder(created), status_code=201)


@protected("sources.mutate")
def create_url_source_route(request: Request, body: UrlSourceBody):
    engine = auth_service(request).engine
    created = _core_call(
        spine_library.create_url_source, engine, _core_actor(request), body.title, body.url
    )
    return JSONResponse(jsonable_encoder(created), status_code=201)


@protected("sources.read")
def list_library_route(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    category: str | None = Query(default=None),
    crawl_status: str | None = Query(default=None),
    source_key: str | None = Query(default=None),
    q: str | None = Query(default=None),
    active: bool | None = Query(default=None),
    usable: bool | None = Query(default=None),
):
    engine = auth_service(request).engine
    page = _core_call(
        lambda: spine_library.list_library(
            engine,
            _core_actor(request),
            limit=limit,
            offset=offset,
            category=category,
            crawl_status=crawl_status,
            source_key=source_key,
            q=q,
            active=active,
            usable=usable,
        )
    )
    return JSONResponse(jsonable_encoder(page))


@protected("sources.read")
def get_library_source_route(request: Request, source_id: uuid.UUID):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(
            _core_call(spine_library.get_library_source, engine, _core_actor(request), source_id)
        )
    )


@protected("sources.mutate")
def bind_source_route(request: Request, spine_id: uuid.UUID, body: BindSourceBody):
    engine = auth_service(request).engine
    bound = _core_call(
        spine_library.bind_source,
        engine,
        _core_actor(request),
        spine_id,
        body.library_source_id,
    )
    return JSONResponse(jsonable_encoder(bound), status_code=201)


@protected("sources.read")
def list_spine_sources_route(request: Request, spine_id: uuid.UUID):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(
            _core_call(spine_library.list_bindings, engine, _core_actor(request), spine_id)
        )
    )


class GenerationRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    library_source_id: uuid.UUID


class CrawlRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    focus: str = Field(default="", max_length=2000)


class EvidenceBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    library_source_id: uuid.UUID
    excerpt: str = Field(min_length=1, max_length=2000)
    crawl_result_id: uuid.UUID | None = None
    locator: str = Field(default="", max_length=512)


@protected("generation.enqueue")
def request_generation_route(request: Request, spine_id: uuid.UUID, body: GenerationRequestBody):
    engine = auth_service(request).engine
    queued = _core_call(
        spine_generation.request_generation,
        engine,
        _core_actor(request),
        spine_id,
        body.library_source_id,
    )
    return JSONResponse(jsonable_encoder(queued), status_code=202)


@protected("generation.read_status")
def read_generation_job_route(request: Request, job_id: uuid.UUID):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(
            _core_call(spine_generation.read_generation_job, engine, _core_actor(request), job_id)
        )
    )


@protected("sources.mutate")
def request_crawl_route(request: Request, source_id: uuid.UUID, body: CrawlRequestBody):
    engine = auth_service(request).engine
    queued = _core_call(
        spine_crawl.request_crawl, engine, _core_actor(request), source_id, body.focus
    )
    return JSONResponse(jsonable_encoder(queued), status_code=202)


@protected("sources.read")
def list_crawls_route(request: Request, source_id: uuid.UUID):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(
            _core_call(spine_crawl.list_crawls, engine, _core_actor(request), source_id)
        )
    )


@protected("sources.read")
def read_crawl_route(request: Request, crawl_id: uuid.UUID):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(_core_call(spine_crawl.get_crawl, engine, _core_actor(request), crawl_id))
    )


@protected("spines.mutate_content")
def add_evidence_route(request: Request, spine_id: uuid.UUID, body: EvidenceBody):
    engine = auth_service(request).engine
    created = _core_call(
        lambda: spine_evidence.add_evidence(
            engine,
            _core_actor(request),
            spine_id,
            library_source_id=body.library_source_id,
            excerpt=body.excerpt,
            crawl_result_id=body.crawl_result_id,
            locator=body.locator,
        )
    )
    return JSONResponse(jsonable_encoder(created), status_code=201)


@protected("sources.read")
def list_evidence_route(request: Request, spine_id: uuid.UUID):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(
            _core_call(spine_evidence.list_evidence, engine, _core_actor(request), spine_id)
        )
    )


class UsmoImportBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: Literal["csv", "jsonl"]
    content: str = Field(min_length=1, max_length=1_048_576)


class ConceptProposalBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    spine_row_id: uuid.UUID
    usmo_entry_id: uuid.UUID
    label: str = Field(min_length=1, max_length=500)


class ConceptDecisionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["APPROVE", "REJECT"]


@protected("usmo_registry.read")
def list_usmo_entries_route(request: Request):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(_core_call(spine_usmo.list_entries, engine, _core_actor(request)))
    )


@protected("admin.usmo_registry.manage")
def import_usmo_entries_route(request: Request, body: UsmoImportBody):
    engine = auth_service(request).engine
    created = _core_call(
        spine_usmo.import_entries, engine, _core_actor(request), body.format, body.content
    )
    return JSONResponse(jsonable_encoder(created), status_code=201)


@protected("usmo.concept_propose")
def propose_concept_route(request: Request, body: ConceptProposalBody):
    engine = auth_service(request).engine
    created = _core_call(
        spine_concepts.propose_concept,
        engine,
        _core_actor(request),
        body.spine_row_id,
        body.usmo_entry_id,
        body.label,
    )
    return JSONResponse(jsonable_encoder(created), status_code=201)


@protected("usmo.concept_decide")
def decide_concept_route(request: Request, concept_id: uuid.UUID, body: ConceptDecisionBody):
    decided = _core_call(
        spine_concepts.decide_concept,
        human_engine(request),
        _core_actor(request),
        concept_id,
        body.decision,
    )
    return JSONResponse(jsonable_encoder(decided))


class CatalogImportBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    catalog_key: str = Field(min_length=2, max_length=120)
    version_label: str = Field(min_length=1, max_length=120)
    format: Literal["csv", "jsonl"]
    content: str = Field(min_length=1, max_length=1_048_576)


class AlignmentProposalBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    concept_id: uuid.UUID
    catalog_item_id: uuid.UUID
    alignment_type: str = Field(min_length=1, max_length=40)
    rationale: str = Field(default="", max_length=2000)


@protected("catalogs.read")
def list_catalog_versions_route(request: Request):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(_core_call(spine_catalogues.list_versions, engine, _core_actor(request)))
    )


@protected("admin.catalogs.manage")
def import_catalog_version_route(request: Request, body: CatalogImportBody):
    engine = auth_service(request).engine
    created = _core_call(
        spine_catalogues.import_version,
        engine,
        _core_actor(request),
        body.catalog_key,
        body.version_label,
        body.format,
        body.content,
    )
    return JSONResponse(jsonable_encoder(created), status_code=201)


@protected("admin.catalogs.activate")
def activate_catalog_version_route(request: Request, version_id: uuid.UUID):
    engine = auth_service(request).engine
    activated = _core_call(
        spine_catalogues.activate_version, engine, _core_actor(request), version_id
    )
    return JSONResponse(jsonable_encoder(activated))


@protected("usmo.alignment_propose")
def propose_alignment_route(request: Request, body: AlignmentProposalBody):
    engine = auth_service(request).engine
    created = _core_call(
        spine_alignments.propose_alignment,
        engine,
        _core_actor(request),
        body.concept_id,
        body.catalog_item_id,
        body.alignment_type,
        body.rationale,
    )
    return JSONResponse(jsonable_encoder(created), status_code=201)


@protected("usmo.alignment_decide")
def decide_alignment_route(request: Request, alignment_id: uuid.UUID, body: ConceptDecisionBody):
    decided = _core_call(
        spine_alignments.decide_alignment,
        human_engine(request),
        _core_actor(request),
        alignment_id,
        body.decision,
    )
    return JSONResponse(jsonable_encoder(decided))


class TaxonomyImportBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    taxonomy_type: str = Field(min_length=1, max_length=60)
    format: Literal["csv", "jsonl"]
    content: str = Field(min_length=1, max_length=1_048_576)


@protected("admin.usmo_registry.manage")
def import_taxonomy_route(request: Request, body: TaxonomyImportBody):
    engine = auth_service(request).engine
    created = _core_call(
        spine_taxonomy.import_nodes,
        engine,
        _core_actor(request),
        body.taxonomy_type,
        body.format,
        body.content,
    )
    return JSONResponse(jsonable_encoder(created), status_code=201)


@protected("usmo_registry.read")
def list_taxonomy_route(request: Request, taxonomy_type: str | None = None):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(
            _core_call(spine_taxonomy.list_nodes, engine, _core_actor(request), taxonomy_type)
        )
    )


@protected("spines.read")
def export_national_route(request: Request, spine_id: uuid.UUID, version_id: uuid.UUID, fmt: str):
    engine = auth_service(request).engine
    body, media, filename = _core_call(
        spine_national_export.export_national,
        engine,
        _core_actor(request),
        spine_id,
        version_id,
        fmt,
    )
    return Response(
        content=body,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@protected("spines.read")
def export_cre_route(request: Request, spine_id: uuid.UUID, version_id: uuid.UUID):
    engine = auth_service(request).engine
    workbook = _core_call(
        spine_cre_export.build_cre_workbook, engine, _core_actor(request), spine_id, version_id
    )
    warning_codes = sorted({w["code"] for w in workbook.warnings})
    return Response(
        content=workbook.content,
        media_type=workbook.media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{workbook.filename}"',
            "X-Content-SHA256": workbook.content_sha256,
            "X-CRE-Row-Count": str(workbook.row_count),
            # Warning codes only; messages stay server-side.
            "X-CRE-Warning-Codes": ",".join(warning_codes),
        },
    )


@protected("spines.read")
def crosswalk_status_route(request: Request):
    return JSONResponse({"enabled": crosswalk_enabled()})


@protected("spines.read")
def crosswalk_candidates_route(request: Request):
    if not crosswalk_enabled():
        fail("NOT_FOUND", "not found", 404)
    return JSONResponse([])


@protected("admin.usmo_registry.manage")
def crosswalk_generate_route(request: Request):
    if not crosswalk_enabled():
        fail("NOT_FOUND", "not found", 404)
    fail("NOT_IMPLEMENTED", "not implemented", 501)


class EnrichmentBinding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    catalog_version_id: uuid.UUID
    field: str = Field(min_length=1, max_length=60)


class EnrichmentRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version_id: uuid.UUID
    bindings: list[EnrichmentBinding] = Field(default_factory=list, max_length=20)


@protected("generation.enqueue")
def request_enrichment_route(request: Request, spine_id: uuid.UUID, body: EnrichmentRequestBody):
    engine = auth_service(request).engine
    queued = _core_call(
        spine_enrichment.request_enrichment,
        engine,
        _core_actor(request),
        spine_id,
        {
            "version_id": str(body.version_id),
            "bindings": [b.model_dump(mode="json") for b in body.bindings],
        },
    )
    return JSONResponse(jsonable_encoder(queued), status_code=202)


@protected("generation.read_status")
def read_enrichment_job_route(request: Request, job_id: uuid.UUID):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(
            _core_call(spine_enrichment.read_enrichment_job, engine, _core_actor(request), job_id)
        )
    )


class K12SetBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    foundation_standards: str = Field(default="", max_length=4000)
    target_credentials: str = Field(default="", max_length=4000)
    credential_blueprint: str = Field(default="", max_length=4000)


class K12RequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cluster: str = Field(default="", max_length=200)
    cluster_code: str = Field(default="", max_length=50)
    sub_cluster: str = Field(default="", max_length=200)
    pathway: str = Field(default="", max_length=200)
    pathway_code: str = Field(default="", max_length=50)
    sets: list[K12SetBody] = Field(default_factory=list, max_length=20)
    # Keys and URLs are validated by spine_platform.k12.service.normalise_inputs.
    source_links: dict[str, str] = Field(default_factory=dict)


@protected("generation.enqueue")
def request_k12_route(request: Request, spine_id: uuid.UUID, body: K12RequestBody):
    engine = auth_service(request).engine
    queued = _core_call(
        spine_k12.request_k12,
        engine,
        _core_actor(request),
        spine_id,
        body.model_dump(mode="json"),
    )
    return JSONResponse(jsonable_encoder(queued), status_code=202)


@protected("generation.read_status")
def read_k12_job_route(request: Request, job_id: uuid.UUID):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(_core_call(spine_k12.read_k12_job, engine, _core_actor(request), job_id))
    )


@protected("reviews.list_assigned")
def review_queue_route(request: Request):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(_core_call(spine_reviews.list_review_queue, engine, _core_actor(request)))
    )


@protected("reviews.list_assigned")
def assigned_reviews_route(request: Request):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(
            _core_call(spine_reviews.list_assigned_reviews, engine, _core_actor(request))
        )
    )


@protected("users.list_sme_directory")
def directory_users_route(
    request: Request, role: str | None = None, include_inactive: bool = False
):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(
            _core_call(
                spine_reviews.list_directory_users,
                engine,
                _core_actor(request),
                role,
                include_inactive,
            )
        )
    )


class ProposalApprovalBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    change: dict


@protected("approvals.read")
def list_approvals_route(request: Request, status_filter: str | None = Query(None, alias="status")):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(
            _core_call(
                spine_approvals.list_proposals,
                engine,
                _core_actor(request),
                status_filter,
            )
        )
    )


class RejectProposalBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=1000)


@protected("approvals.decide")
def reject_proposal_route(request: Request, proposal_id: uuid.UUID, body: RejectProposalBody):
    engine = auth_service(request).engine
    decided = _core_call(
        spine_approvals.reject_proposal,
        engine,
        human_engine(request),
        _core_actor(request),
        proposal_id,
        body.reason,
    )
    return JSONResponse(jsonable_encoder(decided))


@protected("approvals.decide")
def apply_proposal_route(request: Request, proposal_id: uuid.UUID):
    engine = auth_service(request).engine
    applied = _core_call(
        spine_apply.apply_approved,
        engine,
        human_engine(request),
        _core_actor(request),
        proposal_id,
    )
    return JSONResponse(jsonable_encoder(applied))


@protected("approvals.decide")
def approve_proposal_route(request: Request, proposal_id: uuid.UUID, body: ProposalApprovalBody):
    engine = auth_service(request).engine
    decided = _core_call(
        spine_approvals.approve_proposal,
        engine,
        human_engine(request),
        _core_actor(request),
        proposal_id,
        body.change,
    )
    return JSONResponse(jsonable_encoder(decided))


def human_engine(request: Request):
    """Engine for human approval and publication only (spine_human_approver role)."""
    url = os.environ.get("SPINE_HUMAN_DATABASE_URL")
    if not url:
        fail("HUMAN_ROLE_NOT_CONFIGURED", "Human approval is not configured", 503)
    with request.app.state.auth_lock:
        if request.app.state.human_engine is None:
            request.app.state.human_engine = create_engine(
                url, pool_pre_ping=True, hide_parameters=True
            )
        return request.app.state.human_engine


@protected("spines.assign_sme")
def assign_sme_route(
    request: Request, spine_id: uuid.UUID, version_id: uuid.UUID, body: AssignSmeBody
):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(
            _core_call(
                spine_transitions.assign_sme,
                engine,
                _core_actor(request),
                spine_id,
                version_id,
                body.sme_user_id,
            )
        )
    )


@protected("spines.mutate_content")
def submit_route(request: Request, spine_id: uuid.UUID, version_id: uuid.UUID):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(
            _core_call(
                spine_transitions.submit_for_review,
                engine,
                _core_actor(request),
                spine_id,
                version_id,
            )
        )
    )


@protected("reviews.decide")
def request_changes_route(
    request: Request, spine_id: uuid.UUID, version_id: uuid.UUID, body: RequestChangesBody
):
    engine = auth_service(request).engine
    return JSONResponse(
        jsonable_encoder(
            _core_call(
                spine_transitions.request_changes,
                engine,
                _core_actor(request),
                spine_id,
                version_id,
                body.comment,
            )
        )
    )


@protected("reviews.decide")
def approve_route(request: Request, spine_id: uuid.UUID, version_id: uuid.UUID, body: ApproveBody):
    engine = human_engine(request)
    return JSONResponse(
        jsonable_encoder(
            _core_call(
                spine_transitions.approve,
                engine,
                _core_actor(request),
                spine_id,
                version_id,
                body.notes,
            )
        )
    )


@protected("spines.publish")
def publish_route(request: Request, spine_id: uuid.UUID, version_id: uuid.UUID):
    engine = human_engine(request)
    return JSONResponse(
        jsonable_encoder(
            _core_call(
                spine_transitions.publish,
                engine,
                _core_actor(request),
                spine_id,
                version_id,
            )
        )
    )


def _login_sync(engine, email: str, password: str, tenant_slug: str | None = None) -> dict:
    user = spine_identity.login(engine, email, password)
    if user is None:
        fail("INVALID_CREDENTIALS", "Email or password is incorrect", 401)
    tenants = [t for t in user.tenants if tenant_slug is None or t.slug == tenant_slug]
    if not tenants:
        # No active membership (or not in the requested tenant): same answer as a wrong password.
        # Same answer as a wrong password: the sign-in page must not reveal tenant membership.
        fail("INVALID_CREDENTIALS", "Email or password is incorrect", 401)
    token = spine_identity.new_token()
    scope = tenants[0].tenant_id if tenant_slug is not None and tenants else None
    spine_identity.open_session(engine, user.user_id, token, tenant_scope=scope)
    return {
        "access_token": token,
        "token_type": "Bearer",
        "expires_in": spine_identity.TOKEN_TTL_SECONDS,
        "tenants": [
            {
                "id": str(t.tenant_id),
                "slug": t.slug,
                "name": t.name,
                "role": primary_role(t.roles) or "SUPER_ADMIN",
                "roles": [role for role in TENANT_ROLES if role in t.roles],
            }
            for t in tenants
        ],
    }


def _tenant_directory_sync(engine) -> list[dict]:
    with engine.begin() as connection:
        rows = connection.execute(sa.text("SELECT * FROM local_tenant_directory()")).mappings().all()
    return [{"slug": row["slug"], "name": row["name"]} for row in rows]


async def local_tenant_directory(request: Request):
    """Active tenants (slug and name only) for the local landing page. Local mode only."""
    if not database_enabled(os.environ):
        raise HTTPException(status_code=404, detail="Not found")
    tenants = await run_in_threadpool(_tenant_directory_sync, local_engine(request))
    return Response(
        content=json.dumps({"tenants": tenants}),
        media_type="application/json",
        headers={"Cache-Control": "no-store"},
    )


async def local_login(request: Request):
    """Local development password login. Refused unless SPINE_ENV=local with a local secret."""
    if not database_enabled(os.environ):
        raise HTTPException(status_code=404, detail="Not found")
    try:
        body = json.loads(await request.body())
    except (ValueError, UnicodeDecodeError):
        fail("INVALID_REQUEST", "Request body must be JSON", 422)
    email = body.get("email") if isinstance(body, dict) else None
    password = body.get("password") if isinstance(body, dict) else None
    tenant = body.get("tenant") if isinstance(body, dict) else None
    if (
        not isinstance(email, str)
        or not isinstance(password, str)
        or not 3 <= len(email) <= 254
        or not 1 <= len(password) <= 256
    ):
        fail("INVALID_CREDENTIALS", "Email or password is incorrect", 401)
    if tenant is not None and (not isinstance(tenant, str) or not 1 <= len(tenant) <= 64):
        fail("INVALID_REQUEST", "tenant must be a tenant slug", 422)
    engine = local_engine(request)
    payload = await run_in_threadpool(
        _login_sync,
        engine,
        email.strip().lower(),
        password,
        tenant.strip().lower() if tenant else None,
    )
    return Response(
        content=json.dumps(payload),
        media_type="application/json",
        headers={"Cache-Control": "no-store"},
    )


async def error_response(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    detail = (
        exc.detail
        if isinstance(exc.detail, dict)
        else {
            "code": f"HTTP_{exc.status_code}",
            "message": str(exc.detail),
        }
    )
    return JSONResponse(status_code=exc.status_code, content={"error": detail}, headers=exc.headers)


def _mcp_authenticate(application):
    """MCP bearer check: the same AuthService and tenant rules as REST, then spines.read."""

    def authenticate(token, *, host, tenant_header):
        request = SimpleNamespace(app=application)
        try:
            service = auth_service(request)
            actor, _identity = service.authenticate(token, host=host, tenant_header=tenant_header)
        except InvalidIdentity as exc:
            raise MCPAuthError(401, "INVALID_TOKEN", "Invalid access token") from exc
        except TenantDenied as exc:
            raise MCPAuthError(403, "TENANT_DENIED", "Tenant access denied") from exc
        except (
            IdentityUnavailable,
            SQLAlchemyError,
            BotoCoreError,
            ClientError,
            KeyError,
            ValueError,
            RuntimeError,
            OSError,
        ) as exc:
            raise MCPAuthError(
                503, "AUTH_UNAVAILABLE", "Authentication service unavailable"
            ) from exc
        if "spines.read" not in actor.capabilities:
            raise MCPAuthError(403, "FORBIDDEN", "Not allowed to perform this action")
        core_actor = CoreActor(
            user_id=uuid.UUID(str(actor.user_id)),
            tenant_id=uuid.UUID(str(actor.tenant_id)),
            role=actor.role,
            roles=actor.roles,
        )
        return MCPContext(engine=service.engine, actor=core_actor)

    return authenticate


def create_app(*, service=None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application):
        if os.environ.get("SPINE_ENV", "local") != "local" and service is None:
            AuthConfig.from_environment()
            if not all(
                os.environ.get(key)
                for key in (
                    "SPINE_DATABASE_SECRET_ARN",
                    "SPINE_DB_CA_FILE",
                )
            ):
                raise ValueError("Production authentication configuration is required")
        try:
            async with mcp_sessions.run():
                yield
        finally:
            if application.state.owns_auth_engine:
                application.state.auth_service.engine.dispose()

    application = FastAPI(
        title="Academian Spine Platform",
        version="0.1.0",
        dependencies=[Depends(authorize_request)],
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    application.state.auth_service = service
    # Reentrant: auth_service() holds this lock while local_engine() takes it again.
    application.state.auth_lock = RLock()
    application.state.owns_auth_engine = False
    application.state.local_engine = None
    application.state.human_engine = None
    mcp_app, mcp_sessions = build_mcp(_mcp_authenticate(application))
    application.mount("/mcp", mcp_app)
    if database_enabled(os.environ):
        application.add_middleware(
            CORSMiddleware,
            allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"],
            allow_methods=["GET", "POST"],
            allow_headers=["Authorization", "X-Tenant-Id", "Content-Type"],
            allow_credentials=False,
        )
    application.add_api_route("/health", health, methods=["GET"])
    application.add_api_route(LOCAL_LOGIN_PATH, local_login, methods=["POST"])
    application.add_api_route(LOCAL_TENANTS_PATH, local_tenant_directory, methods=["GET"])
    application.add_api_route("/api/v1/admin/users", admin_list_members, methods=["GET"])
    application.add_api_route("/api/v1/admin/users", admin_create_member, methods=["POST"])
    application.add_api_route(
        "/api/v1/admin/users/{user_id}/roles", admin_set_member_roles, methods=["PUT"]
    )
    application.add_api_route(
        "/api/v1/admin/users/{user_id}/active", admin_set_member_active, methods=["POST"]
    )
    application.add_api_route(
        "/api/v1/admin/users/{user_id}/password", admin_set_member_password, methods=["POST"]
    )
    application.add_api_route("/api/v1/me", me, methods=["GET"])
    application.add_api_route("/api/v1/auth/logout", logout, methods=["POST"])
    application.add_api_route(
        "/api/v1/spines/{spine_id}/export", export_spine_national, methods=["GET"]
    )
    application.add_api_route(
        "/api/v1/spines", create_spine_route, methods=["POST"], status_code=201
    )
    application.add_api_route("/api/v1/spines", list_spines_route, methods=["GET"])
    application.add_api_route("/api/v1/spines/{spine_id}", get_spine_route, methods=["GET"])
    application.add_api_route(
        "/api/v1/spines/{spine_id}/versions", list_versions_route, methods=["GET"]
    )
    application.add_api_route(
        "/api/v1/spines/{spine_id}/versions/{version_id}/rows", list_rows_route, methods=["GET"]
    )
    application.add_api_route(
        "/api/v1/spines/{spine_id}/versions/{version_id}/rows",
        add_row_route,
        methods=["POST"],
    )
    application.add_api_route(
        "/api/v1/spines/{spine_id}/versions/{version_id}/rows/{row_id}",
        update_row_route,
        methods=["PATCH"],
    )
    application.add_api_route(
        "/api/v1/spines/{spine_id}/versions/{version_id}/clone",
        clone_version_route,
        methods=["POST"],
    )
    application.add_api_route(
        "/api/v1/spines/{spine_id}/versions/{version_id}/validation",
        validate_version_route,
        methods=["GET"],
    )
    application.add_api_route(
        "/api/v1/spines/{spine_id}/versions/{version_id}/audit",
        list_audit_route,
        methods=["GET"],
    )
    application.add_api_route("/api/v1/library/text", create_text_source_route, methods=["POST"])
    application.add_api_route("/api/v1/library/url", create_url_source_route, methods=["POST"])
    application.add_api_route("/api/v1/library", list_library_route, methods=["GET"])
    application.add_api_route(
        "/api/v1/library/{source_id}", get_library_source_route, methods=["GET"]
    )
    application.add_api_route(
        "/api/v1/spines/{spine_id}/sources", bind_source_route, methods=["POST"]
    )
    application.add_api_route(
        "/api/v1/spines/{spine_id}/sources", list_spine_sources_route, methods=["GET"]
    )
    application.add_api_route(
        "/api/v1/spines/{spine_id}/generation-jobs", request_generation_route, methods=["POST"]
    )
    application.add_api_route(
        "/api/v1/generation-jobs/{job_id}", read_generation_job_route, methods=["GET"]
    )
    application.add_api_route(
        "/api/v1/library/{source_id}/crawls", request_crawl_route, methods=["POST"]
    )
    application.add_api_route(
        "/api/v1/library/{source_id}/crawls", list_crawls_route, methods=["GET"]
    )
    application.add_api_route("/api/v1/crawls/{crawl_id}", read_crawl_route, methods=["GET"])
    application.add_api_route(
        "/api/v1/spines/{spine_id}/evidence", add_evidence_route, methods=["POST"]
    )
    application.add_api_route(
        "/api/v1/spines/{spine_id}/evidence", list_evidence_route, methods=["GET"]
    )
    application.add_api_route("/api/v1/usmo/entries", list_usmo_entries_route, methods=["GET"])
    application.add_api_route(
        "/api/v1/usmo/entries/import", import_usmo_entries_route, methods=["POST"], status_code=201
    )
    application.add_api_route("/api/v1/usmo/concepts", propose_concept_route, methods=["POST"])
    application.add_api_route(
        "/api/v1/usmo/concepts/{concept_id}/decision", decide_concept_route, methods=["POST"]
    )
    application.add_api_route(
        "/api/v1/catalogs/versions", list_catalog_versions_route, methods=["GET"]
    )
    application.add_api_route(
        "/api/v1/catalogs/versions/import",
        import_catalog_version_route,
        methods=["POST"],
        status_code=201,
    )
    application.add_api_route(
        "/api/v1/catalogs/versions/{version_id}/activate",
        activate_catalog_version_route,
        methods=["POST"],
    )
    application.add_api_route("/api/v1/usmo/alignments", propose_alignment_route, methods=["POST"])
    application.add_api_route(
        "/api/v1/usmo/alignments/{alignment_id}/decision", decide_alignment_route, methods=["POST"]
    )
    application.add_api_route(
        "/api/v1/usmo/taxonomy/import", import_taxonomy_route, methods=["POST"], status_code=201
    )
    application.add_api_route("/api/v1/usmo/taxonomy/nodes", list_taxonomy_route, methods=["GET"])
    application.add_api_route(
        "/api/v1/spines/{spine_id}/versions/{version_id}/export/{fmt}",
        export_national_route,
        methods=["GET"],
    )
    application.add_api_route(
        "/api/v1/spines/{spine_id}/versions/{version_id}/cre-export",
        export_cre_route,
        methods=["GET"],
    )
    application.add_api_route("/api/v1/crosswalk/status", crosswalk_status_route, methods=["GET"])
    application.add_api_route(
        "/api/v1/crosswalk/candidates", crosswalk_candidates_route, methods=["GET"]
    )
    application.add_api_route(
        "/api/v1/crosswalk/candidates/generate", crosswalk_generate_route, methods=["POST"]
    )
    application.add_api_route(
        "/api/v1/spines/{spine_id}/enrichment-jobs",
        request_enrichment_route,
        methods=["POST"],
        status_code=202,
    )
    application.add_api_route(
        "/api/v1/enrichment-jobs/{job_id}", read_enrichment_job_route, methods=["GET"]
    )
    application.add_api_route(
        "/api/v1/spines/{spine_id}/k12-generation-jobs",
        request_k12_route,
        methods=["POST"],
        status_code=202,
    )
    application.add_api_route(
        "/api/v1/k12-generation-jobs/{job_id}", read_k12_job_route, methods=["GET"]
    )
    application.add_api_route("/api/v1/reviews/queue", review_queue_route, methods=["GET"])
    application.add_api_route("/api/v1/reviews/assigned", assigned_reviews_route, methods=["GET"])
    application.add_api_route("/api/v1/directory/users", directory_users_route, methods=["GET"])
    application.add_api_route("/api/v1/approvals", list_approvals_route, methods=["GET"])
    application.add_api_route(
        "/api/v1/approvals/{proposal_id}/approve", approve_proposal_route, methods=["POST"]
    )
    application.add_api_route(
        "/api/v1/approvals/{proposal_id}/reject", reject_proposal_route, methods=["POST"]
    )
    application.add_api_route(
        "/api/v1/approvals/{proposal_id}/apply", apply_proposal_route, methods=["POST"]
    )
    transition_routes = [
        ("/assign-sme", assign_sme_route),
        ("/submit", submit_route),
        ("/request-changes", request_changes_route),
        ("/approve", approve_route),
        ("/publish", publish_route),
    ]
    for suffix, endpoint in transition_routes:
        application.add_api_route(
            f"/api/v1/spines/{{spine_id}}/versions/{{version_id}}{suffix}",
            endpoint,
            methods=["POST"],
        )
    application.add_exception_handler(StarletteHTTPException, error_response)

    @application.middleware("http")
    async def private_responses(request, call_next):
        response = await call_next(request)
        if request.url.path != "/health":
            response.headers["Cache-Control"] = "no-store"
        return response

    return application


app = create_app()
