"""FastAPI application factory.

Startup fails closed when production-like settings are unsafe. CORS allows only
explicitly configured origins. Error responses never include stack traces or
internal details.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    approvals,
    auth,
    catalogs,
    crawl,
    crosswalk,
    directory,
    enrichment,
    export_cre,
    generation,
    health,
    k12,
    library,
    mcp_clients,
    spines,
    usmo,
)
from app.core.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    settings.validate_for_environment()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/docs" if settings.app_env in ("local", "test") else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.app_env in ("local", "test") else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Tenant-Slug"],
    )

    @app.middleware("http")
    async def security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(spines.router)
    app.include_router(library.router)
    app.include_router(export_cre.router)
    app.include_router(generation.router)
    app.include_router(usmo.router)
    app.include_router(catalogs.router)
    app.include_router(crosswalk.router)
    app.include_router(mcp_clients.router)
    app.include_router(approvals.router)
    app.include_router(directory.router)
    app.include_router(enrichment.router)
    app.include_router(crawl.router)
    app.include_router(k12.router)
    return app


app = create_app()
