"""Explicitly authorized API with Cognito identities and tenant-scoped roles."""

import os
import uuid
from contextlib import asynccontextmanager
from threading import Lock

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from spine_platform.auth.config import AuthConfig
from spine_platform.auth.permissions import KNOWN
from spine_platform.auth.service import AuthService, TenantDenied
from spine_platform.auth.tokens import IdentityUnavailable, InvalidIdentity, TokenVerifier
from spine_platform.db.session import engine_from_secret
from spine_platform.export.national import CSV_MEDIA_TYPE
from spine_platform.spines.export_service import Actor as SpineActor
from spine_platform.spines.export_service import ExportError, export_national_csv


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


def auth_service(request):
    with request.app.state.auth_lock:
        if request.app.state.auth_service is None:
            config = AuthConfig.from_environment()
            engine = engine_from_secret(
                os.environ["SPINE_DATABASE_SECRET_ARN"], os.environ["SPINE_DB_CA_FILE"]
            )
            request.app.state.auth_service = AuthService(config, TokenVerifier(config), engine)
            request.app.state.owns_auth_engine = True
        return request.app.state.auth_service


async def health() -> dict[str, str]:
    """Public liveness only; never inspect data, credentials or tenant state."""
    return {"status": "ok"}


def authorize_request(request: Request) -> None:
    # Exact callable allow-list, not a path prefix that could expose future routes.
    if request.scope.get("endpoint") is health:
        return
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
    application.state.auth_lock = Lock()
    application.state.owns_auth_engine = False
    application.add_api_route("/health", health, methods=["GET"])
    application.add_api_route("/api/v1/me", me, methods=["GET"])
    application.add_api_route("/api/v1/auth/logout", logout, methods=["POST"])
    application.add_api_route(
        "/api/v1/spines/{spine_id}/export", export_spine_national, methods=["GET"]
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
