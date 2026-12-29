"""FastAPI dependencies: database session, tenant resolution, and authorization.

Every protected route depends on ``authenticated_principal`` or on
``require_roles(...)``. A route without one of these is not authorized
(deny by default). Public routes are listed explicitly in the health and auth modules.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import MembershipRole, Tenant
from app.db.session import db_session, set_tenant_context
from app.services.identity import AccessDenied, AuthenticationFailed, Principal, resolve_principal

TENANT_HEADER = "X-Tenant-Slug"
SLUG_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")

bearer_scheme = HTTPBearer(auto_error=False)


def get_settings_dep() -> Settings:
    return get_settings()


DbSession = Annotated[Session, Depends(db_session)]
AppSettings = Annotated[Settings, Depends(get_settings_dep)]


def parse_tenant_slug(raw: str | None) -> str:
    """Validate the tenant selector. Reject anything that is not a plain slug."""
    if raw is None or not SLUG_PATTERN.fullmatch(raw.strip().lower()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="invalid tenant selector"
        )
    return raw.strip().lower()


def resolve_tenant_id(db: Session, slug: str) -> uuid.UUID:
    """Look up an active tenant by slug. The tenants table has no RLS by design."""
    tenant_id = db.scalar(select(Tenant.id).where(Tenant.slug == slug, Tenant.is_active.is_(True)))
    if tenant_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid credentials")
    return tenant_id


def authenticated_principal(
    db: DbSession,
    settings: AppSettings,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    tenant_header: Annotated[str | None, Header(alias=TENANT_HEADER)] = None,
) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="not authenticated")
    slug = parse_tenant_slug(tenant_header)
    tenant_id = resolve_tenant_id(db, slug)
    try:
        return resolve_principal(
            db, settings=settings, token=credentials.credentials, requested_tenant_id=tenant_id
        )
    except AuthenticationFailed as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="not authenticated"
        ) from exc
    except AccessDenied as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden") from exc


Principal_ = Annotated[Principal, Depends(authenticated_principal)]


def require_roles(*allowed: MembershipRole) -> Callable[..., Principal]:
    """Build a dependency that admits only the listed membership roles."""
    allowed_set = frozenset(allowed)

    def _dependency(principal: Principal_) -> Principal:
        if principal.membership.role not in allowed_set:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
        return principal

    return _dependency


def tenant_scoped(db: Session, tenant_id: uuid.UUID) -> None:
    """Re-bind the tenant context for a session that is already open."""
    set_tenant_context(db, tenant_id)
