"""Authentication endpoints. Login is public and rate-limited; the others are authenticated."""

from __future__ import annotations

import uuid
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.api.deps import (
    TENANT_HEADER,
    AppSettings,
    DbSession,
    Principal_,
    parse_tenant_slug,
)
from app.core.rate_limit import FixedWindowRateLimiter, RateLimitExceeded
from app.db.models import MembershipRole
from app.services import identity
from app.services.identity import AuthenticationFailed

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@lru_cache(maxsize=1)
def _limiter(max_hits: int, window: int) -> FixedWindowRateLimiter:
    return FixedWindowRateLimiter(max_hits=max_hits, window_seconds=window)


def get_login_limiter(settings: AppSettings) -> FixedWindowRateLimiter:
    return _limiter(settings.login_rate_limit_attempts, settings.login_rate_limit_window_seconds)


LoginLimiter = Annotated[FixedWindowRateLimiter, Depends(get_login_limiter)]


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: str


class MeResponse(BaseModel):
    user_id: uuid.UUID
    email: str
    name: str
    tenant_id: uuid.UUID
    tenant_slug: str
    role: MembershipRole


@router.post("/login", response_model=TokenResponse, summary="Log in to one tenant")
def login(
    body: LoginRequest,
    request: Request,
    db: DbSession,
    settings: AppSettings,
    limiter: LoginLimiter,
    tenant_header: Annotated[str | None, Header(alias=TENANT_HEADER)] = None,
) -> TokenResponse:
    slug = parse_tenant_slug(tenant_header)
    email_key = body.email.lower()
    client = request.client.host if request.client else "unknown"
    try:
        limiter.check(f"email:{slug}:{email_key}")
        limiter.check(f"ip:{client}")
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="too many attempts",
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc

    try:
        issued = identity.login(
            db,
            settings=settings,
            tenant_slug=slug,
            email=body.email,
            password=body.password,
        )
    except AuthenticationFailed as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid credentials"
        ) from exc

    limiter.reset(f"email:{slug}:{email_key}")
    return TokenResponse(
        access_token=issued.token,
        expires_at=issued.expires_at.isoformat(),
    )


@router.get("/me", response_model=MeResponse, summary="Current identity in the selected tenant")
def me(principal: Principal_) -> MeResponse:
    return MeResponse(
        user_id=principal.user.id,
        email=principal.user.email,
        name=principal.user.name,
        tenant_id=principal.tenant.id,
        tenant_slug=principal.tenant.slug,
        role=principal.membership.role,
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Revoke the current session",
)
def logout(
    principal: Principal_,
    db: DbSession,
) -> None:
    identity.revoke_session(db, tenant_id=principal.tenant.id, session_id=principal.session_id)
