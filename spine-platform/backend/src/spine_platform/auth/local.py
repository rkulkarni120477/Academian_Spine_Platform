"""Local development identity: scrypt passwords and HS256 tokens (SPINE_ENV=local only).

This is not used outside local mode. Tokens are signed with SPINE_LOCAL_AUTH_SECRET and carry the
same subject and tenant claims the Cognito path uses, so the rest of authorization is shared.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
import uuid
from dataclasses import dataclass

import jwt

from .tokens import InvalidIdentity, VerifiedIdentity

ISSUER = "spine-local"
CLIENT_ID = "spine-local-web"
SCOPE = "spine-api/access"
TENANT_CLAIM = "custom:tenant_ids"
TOKEN_TTL_SECONDS = 3600
MIN_SECRET_LENGTH = 32
_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}


@dataclass(frozen=True)
class LocalConfig:
    """The fields AuthService reads from its configuration."""

    api_host: str
    tenant_domain: str = "local.invalid"
    tenant_claim: str = TENANT_CLAIM
    required_scope: str = SCOPE


def local_enabled(environ) -> bool:
    secret = environ.get("SPINE_LOCAL_AUTH_SECRET", "")
    return environ.get("SPINE_ENV") == "local" and len(secret) >= MIN_SECRET_LENGTH


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, **_SCRYPT)
    encode = lambda raw: base64.b64encode(raw).decode("ascii")  # noqa: E731
    return f"scrypt${_SCRYPT['n']}${_SCRYPT['r']}${_SCRYPT['p']}${encode(salt)}${encode(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_b64, digest_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(digest_b64)
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=base64.b64decode(salt_b64),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def issue_token(
    *, subject: str, tenant_ids: list[uuid.UUID], secret: str, now: float | None = None
) -> tuple[str, str]:
    """Return (token, family_id). The family id is the revocable session handle."""
    issued = int(time.time() if now is None else now)
    family_id = secrets.token_urlsafe(24)
    claims = {
        "iss": ISSUER,
        "sub": subject,
        "token_use": "access",
        "client_id": CLIENT_ID,
        "scope": SCOPE,
        "origin_jti": family_id,
        "auth_time": issued,
        "iat": issued,
        "exp": issued + TOKEN_TTL_SECONDS,
        TENANT_CLAIM: [str(tenant) for tenant in tenant_ids],
    }
    return jwt.encode(claims, secret, algorithm="HS256"), family_id


class LocalTokenVerifier:
    """Same interface as the Cognito TokenVerifier: verify(token) -> VerifiedIdentity."""

    def __init__(self, secret: str):
        if len(secret) < MIN_SECRET_LENGTH:
            raise ValueError("Local signing secret is too short")
        self._secret = secret

    def verify(self, token: str) -> VerifiedIdentity:
        if len(token) > 8192:
            raise InvalidIdentity()
        try:
            header = jwt.get_unverified_header(token)
            if header.get("alg") != "HS256":
                raise InvalidIdentity()
            claims = jwt.decode(
                token,
                self._secret,
                algorithms=["HS256"],
                issuer=ISSUER,
                options={
                    "verify_aud": False,
                    "require": [
                        "exp",
                        "iat",
                        "auth_time",
                        "sub",
                        "iss",
                        "token_use",
                        "origin_jti",
                        TENANT_CLAIM,
                    ],
                },
            )
        except jwt.PyJWTError as exc:
            raise InvalidIdentity() from exc
        if claims.get("token_use") != "access" or claims.get("client_id") != CLIENT_ID:
            raise InvalidIdentity()
        if claims.get("scope") != SCOPE:
            raise InvalidIdentity()
        try:
            tenant_ids = tuple(uuid.UUID(str(value)) for value in claims[TENANT_CLAIM])
        except (ValueError, TypeError) as exc:
            raise InvalidIdentity() from exc
        if not tenant_ids or not isinstance(claims["sub"], str):
            raise InvalidIdentity()
        family_hash = hashlib.sha256(str(claims["origin_jti"]).encode("utf-8")).hexdigest()
        return VerifiedIdentity(
            subject=claims["sub"], tenant_ids=tenant_ids, family_hash=family_hash
        )
