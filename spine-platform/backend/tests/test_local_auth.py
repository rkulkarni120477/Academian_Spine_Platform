"""Local development password login (SPINE_ENV=local only).

No database is needed here: password hashing, token rules, and the route's refusal and
validation paths. Login against the real local_credentials table was checked by hand
against the local cluster (see DECISIONS-LOG.md).
"""

import time
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient

from spine_platform.auth.local import (
    LocalTokenVerifier,
    hash_password,
    issue_token,
    local_enabled,
    verify_password,
)
from spine_platform.auth.tokens import InvalidIdentity
from spine_platform.main import create_app

SECRET = "s" * 64
OTHER_SECRET = "t" * 64
TENANT = uuid.UUID("11111111-1111-4111-8111-111111111111")
LOGIN = "/api/v1/auth/local/login"


def test_password_hash_verifies_only_the_right_password():
    stored = hash_password("academian123")
    assert stored.startswith("scrypt$")
    assert verify_password("academian123", stored)
    assert not verify_password("academian124", stored)
    assert not verify_password("", stored)


def test_password_hash_is_salted():
    assert hash_password("same-password") != hash_password("same-password")


@pytest.mark.parametrize("stored", ["", "scrypt$1$2$3", "bcrypt$x$y$z$w$v", "scrypt$a$b$c$d$e"])
def test_malformed_stored_hash_never_verifies(stored):
    assert not verify_password("academian123", stored)


def test_local_mode_needs_env_flag_and_long_secret():
    assert local_enabled({"SPINE_ENV": "local", "SPINE_LOCAL_AUTH_SECRET": SECRET})
    assert not local_enabled({"SPINE_ENV": "production", "SPINE_LOCAL_AUTH_SECRET": SECRET})
    assert not local_enabled({"SPINE_ENV": "local", "SPINE_LOCAL_AUTH_SECRET": "short"})
    assert not local_enabled({"SPINE_LOCAL_AUTH_SECRET": SECRET})


def test_issued_token_verifies_with_subject_and_tenant():
    token, _family = issue_token(subject="sub-1", tenant_ids=[TENANT], secret=SECRET)
    identity = LocalTokenVerifier(SECRET).verify(token)
    assert identity.subject == "sub-1"
    assert identity.tenant_ids == (TENANT,)


def test_token_signed_with_other_secret_is_rejected():
    token, _ = issue_token(subject="sub-1", tenant_ids=[TENANT], secret=OTHER_SECRET)
    with pytest.raises(InvalidIdentity):
        LocalTokenVerifier(SECRET).verify(token)


def test_tampered_payload_is_rejected():
    token, _ = issue_token(subject="sub-1", tenant_ids=[TENANT], secret=SECRET)
    header, _payload, signature = token.split(".")
    forged = jwt.encode({"sub": "someone-else"}, "x", algorithm="HS256")
    forged_payload = forged.split(".")[1]
    with pytest.raises(InvalidIdentity):
        LocalTokenVerifier(SECRET).verify(f"{header}.{forged_payload}.{signature}")


def test_unsigned_none_algorithm_is_rejected():
    claims = {
        "iss": "spine-local",
        "sub": "sub-1",
        "token_use": "access",
        "client_id": "spine-local-web",
        "scope": "spine-api/access",
        "origin_jti": "family",
        "auth_time": int(time.time()),
        "iat": int(time.time()),
        "exp": int(time.time()) + 600,
        "custom:tenant_ids": [str(TENANT)],
    }
    token = jwt.encode(claims, None, algorithm="none")
    with pytest.raises(InvalidIdentity):
        LocalTokenVerifier(SECRET).verify(token)


def test_expired_token_is_rejected():
    token, _ = issue_token(
        subject="sub-1", tenant_ids=[TENANT], secret=SECRET, now=time.time() - 7200
    )
    with pytest.raises(InvalidIdentity):
        LocalTokenVerifier(SECRET).verify(token)


def test_token_from_another_issuer_is_rejected():
    claims = {
        "iss": "https://cognito-idp.example",
        "sub": "sub-1",
        "token_use": "access",
        "client_id": "spine-local-web",
        "scope": "spine-api/access",
        "origin_jti": "family",
        "auth_time": int(time.time()),
        "iat": int(time.time()),
        "exp": int(time.time()) + 600,
        "custom:tenant_ids": [str(TENANT)],
    }
    token = jwt.encode(claims, SECRET, algorithm="HS256")
    with pytest.raises(InvalidIdentity):
        LocalTokenVerifier(SECRET).verify(token)


def test_verifier_refuses_short_secret():
    with pytest.raises(ValueError):
        LocalTokenVerifier("short")


def test_login_route_absent_when_not_local(monkeypatch):
    monkeypatch.setenv("SPINE_ENV", "production")
    monkeypatch.setenv("SPINE_LOCAL_AUTH_SECRET", SECRET)
    client = TestClient(create_app())
    response = client.post(LOGIN, json={"email": "creator@local.invalid", "password": "x"})
    assert response.status_code == 404


def test_login_route_refuses_when_local_secret_is_missing(monkeypatch):
    monkeypatch.setenv("SPINE_ENV", "local")
    monkeypatch.delenv("SPINE_LOCAL_AUTH_SECRET", raising=False)
    client = TestClient(create_app())
    response = client.post(LOGIN, json={"email": "creator@local.invalid", "password": "x"})
    assert response.status_code == 404


@pytest.fixture
def local_client(monkeypatch):
    monkeypatch.setenv("SPINE_ENV", "local")
    monkeypatch.setenv("SPINE_LOCAL_AUTH_SECRET", SECRET)
    # Validation rejects these bodies before the database is touched.
    monkeypatch.setenv("SPINE_LOCAL_DATABASE_URL", "postgresql+psycopg://nobody:x@127.0.0.1:1/none")
    return TestClient(create_app())


def test_login_rejects_non_json_body(local_client):
    response = local_client.post(
        LOGIN, content=b"not json", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


@pytest.mark.parametrize(
    "body",
    [
        {"email": "ab", "password": "x"},
        {"email": "creator@local.invalid"},
        {"email": "creator@local.invalid", "password": ""},
        ["creator@local.invalid", "x"],
    ],
)
def test_login_rejects_invalid_credentials_shape(local_client, body):
    response = local_client.post(LOGIN, json=body)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_protected_route_rejects_local_token_without_tenant_header(local_client):
    token, _ = issue_token(subject="sub-1", tenant_ids=[TENANT], secret=SECRET)
    response = local_client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "TENANT_DENIED"
