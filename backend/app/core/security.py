"""Password hashing and signed access tokens.

Passwords use bcrypt, matching the reference application's stored hashes.
Tokens are HS256 JWTs bound to a server-side session row, so logout and
revocation take effect immediately.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt

from app.core.config import Settings

TOKEN_ALGORITHM = "HS256"
TOKEN_AUDIENCE = "academian-spine-api"
MIN_PASSWORD_LENGTH = 12
# bcrypt ignores bytes past 72; refuse longer input rather than truncate silently.
MAX_PASSWORD_BYTES = 72


class PasswordPolicyError(ValueError):
    """Raised when a password does not meet the minimum policy."""


class TokenError(Exception):
    """Raised for any invalid, expired, or mis-scoped token."""


def validate_password_policy(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise PasswordPolicyError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters")
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise PasswordPolicyError("Password is too long")


def hash_password(password: str, rounds: int) -> str:
    validate_password_policy(password)
    salt = bcrypt.gensalt(rounds=rounds)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("ascii")


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except ValueError:
        return False


@dataclass(frozen=True)
class AccessClaims:
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    session_id: uuid.UUID
    expires_at: datetime


def create_access_token(
    *,
    settings: Settings,
    user_id: uuid.UUID,
    tenant_id: uuid.UUID,
    session_id: uuid.UUID,
    now: datetime | None = None,
) -> tuple[str, datetime]:
    issued = now or datetime.now(UTC)
    expires = issued + timedelta(minutes=settings.auth_token_ttl_minutes)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "tid": str(tenant_id),
        "sid": str(session_id),
        "iat": int(issued.timestamp()),
        "exp": int(expires.timestamp()),
        "aud": TOKEN_AUDIENCE,
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(payload, settings.auth_secret.get_secret_value(), algorithm=TOKEN_ALGORITHM)
    return token, expires


def decode_access_token(*, settings: Settings, token: str) -> AccessClaims:
    try:
        payload = jwt.decode(
            token,
            settings.auth_secret.get_secret_value(),
            algorithms=[TOKEN_ALGORITHM],
            audience=TOKEN_AUDIENCE,
            options={"require": ["sub", "tid", "sid", "exp", "aud"]},
        )
        return AccessClaims(
            user_id=uuid.UUID(str(payload["sub"])),
            tenant_id=uuid.UUID(str(payload["tid"])),
            session_id=uuid.UUID(str(payload["sid"])),
            expires_at=datetime.fromtimestamp(int(payload["exp"]), tz=UTC),
        )
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise TokenError("invalid token") from exc
