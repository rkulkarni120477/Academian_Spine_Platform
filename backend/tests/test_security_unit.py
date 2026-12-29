"""Unit tests: password hashing, tokens, settings guards, and the rate limiter."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import Settings
from app.core.rate_limit import FixedWindowRateLimiter, RateLimitExceeded
from app.core.security import (
    TOKEN_AUDIENCE,
    PasswordPolicyError,
    TokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    validate_password_policy,
    verify_password,
)

SECRET = "unit-test-secret-" + "y" * 40


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "app_env": "test",
        "auth_secret": SECRET,
        "auth_token_ttl_minutes": 30,
        "bcrypt_rounds": 10,
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def test_password_hash_verifies_and_rejects_wrong_password() -> None:
    hashed = hash_password("a-long-enough-pass", rounds=10)
    assert hashed.startswith("$2")
    assert verify_password("a-long-enough-pass", hashed)
    assert not verify_password("a-long-enough-fail", hashed)


def test_password_policy_enforces_minimum_and_bcrypt_limit() -> None:
    with pytest.raises(PasswordPolicyError):
        validate_password_policy("short")
    with pytest.raises(PasswordPolicyError):
        validate_password_policy("x" * 73)


def test_verify_handles_missing_and_malformed_hash_without_raising() -> None:
    assert verify_password("anything-long-enough", None) is False
    assert verify_password("anything-long-enough", "not-a-bcrypt-hash") is False


def test_token_round_trip_carries_user_tenant_and_session() -> None:
    settings = _settings()
    user, tenant, session = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    token, _ = create_access_token(
        settings=settings, user_id=user, tenant_id=tenant, session_id=session
    )
    claims = decode_access_token(settings=settings, token=token)
    assert (claims.user_id, claims.tenant_id, claims.session_id) == (user, tenant, session)


def test_expired_token_is_rejected() -> None:
    settings = _settings()
    past = datetime.now(UTC) - timedelta(hours=3)
    token, _ = create_access_token(
        settings=settings,
        user_id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        now=past,
    )
    with pytest.raises(TokenError):
        decode_access_token(settings=settings, token=token)


def test_token_signed_with_other_secret_is_rejected() -> None:
    token, _ = create_access_token(
        settings=_settings(), user_id=uuid.uuid4(), tenant_id=uuid.uuid4(), session_id=uuid.uuid4()
    )
    with pytest.raises(TokenError):
        decode_access_token(
            settings=_settings(auth_secret="another-secret-" + "z" * 40), token=token
        )


def test_token_for_other_audience_is_rejected() -> None:
    forged = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "tid": str(uuid.uuid4()),
            "sid": str(uuid.uuid4()),
            "exp": int((datetime.now(UTC) + timedelta(minutes=5)).timestamp()),
            "aud": "some-other-api",
        },
        SECRET,
        algorithm="HS256",
    )
    assert TOKEN_AUDIENCE != "some-other-api"
    with pytest.raises(TokenError):
        decode_access_token(settings=_settings(), token=forged)


def test_alg_none_token_is_rejected() -> None:
    unsigned = jwt.encode(
        {"sub": "x", "aud": TOKEN_AUDIENCE, "exp": 4102444800}, key="", algorithm="none"
    )
    with pytest.raises(TokenError):
        decode_access_token(settings=_settings(), token=unsigned)


def test_wildcard_cors_is_refused() -> None:
    with pytest.raises(ValueError):
        _settings(cors_origins="*")


def test_production_refuses_default_secret() -> None:
    settings = _settings(
        app_env="production", auth_secret="local-dev-only-secret-change-me-0123456789"
    )
    with pytest.raises(ValueError):
        settings.validate_for_environment()


def test_rate_limiter_blocks_after_limit_and_reports_retry_after() -> None:
    limiter = FixedWindowRateLimiter(max_hits=2, window_seconds=60)
    limiter.check("k", now=0.0)
    limiter.check("k", now=1.0)
    with pytest.raises(RateLimitExceeded) as excinfo:
        limiter.check("k", now=2.0)
    assert excinfo.value.retry_after_seconds >= 1
    limiter.check("k", now=61.5)  # window slid past the first two hits


def test_rate_limiter_keys_are_independent() -> None:
    limiter = FixedWindowRateLimiter(max_hits=1, window_seconds=60)
    limiter.check("a", now=0.0)
    limiter.check("b", now=0.0)
