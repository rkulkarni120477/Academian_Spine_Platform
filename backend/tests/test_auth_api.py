"""Integration tests for the auth API: login, identity, logout, and tenant boundaries."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from tests.conftest import PASSWORD, requires_db
from tests.helpers import seed_tenant, seed_user

pytestmark = requires_db

LOGIN = "/api/v1/auth/login"


@pytest.fixture
def client(clean_db: None, reset_limiter: None) -> Iterator[TestClient]:  # noqa: ARG001
    from app.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture
def two_tenants(owner_engine) -> dict[str, object]:  # type: ignore[no-untyped-def]
    a = seed_tenant(owner_engine, "alpha")
    b = seed_tenant(owner_engine, "bravo")
    creator = seed_user(
        owner_engine,
        email="creator@alpha.example.com",
        password=PASSWORD,
        tenant_id=a,
        role="CREATOR",
    )
    seed_user(
        owner_engine,
        email="viewer@bravo.example.com",
        password=PASSWORD,
        tenant_id=b,
        role="VIEWER",
    )
    return {"alpha": a, "bravo": b, "creator": creator}


def _login(client: TestClient, tenant: str, email: str, password: str = PASSWORD):  # type: ignore[no-untyped-def]
    return client.post(
        LOGIN, json={"email": email, "password": password}, headers={"X-Tenant-Slug": tenant}
    )


def test_health_and_ready_are_public(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready"}


def test_login_then_me_returns_identity_in_the_selected_tenant(
    client: TestClient, two_tenants
) -> None:  # type: ignore[no-untyped-def]
    resp = _login(client, "alpha", "creator@alpha.example.com")
    assert resp.status_code == 200
    token = resp.json()["access_token"]

    me = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}", "X-Tenant-Slug": "alpha"}
    )
    assert me.status_code == 200
    body = me.json()
    assert body["tenant_slug"] == "alpha"
    assert body["role"] == "CREATOR"
    assert body["email"] == "creator@alpha.example.com"


def test_wrong_password_and_unknown_email_return_the_same_response(
    client: TestClient, two_tenants
) -> None:  # type: ignore[no-untyped-def]
    wrong = _login(client, "alpha", "creator@alpha.example.com", password="not-the-password-x")
    unknown = _login(client, "alpha", "nobody@alpha.example.com", password="not-the-password-x")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_user_without_membership_in_tenant_cannot_log_in_there(
    client: TestClient, two_tenants
) -> None:  # type: ignore[no-untyped-def]
    # creator@alpha.example.com has a valid password but no membership in bravo.
    resp = _login(client, "bravo", "creator@alpha.example.com")
    assert resp.status_code == 401
    assert resp.json() == {"detail": "invalid credentials"}


def test_token_from_tenant_a_is_rejected_for_tenant_b(client: TestClient, two_tenants) -> None:  # type: ignore[no-untyped-def]
    token = _login(client, "alpha", "creator@alpha.example.com").json()["access_token"]
    cross = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}", "X-Tenant-Slug": "bravo"}
    )
    assert cross.status_code == 403


def test_protected_route_denies_missing_token_and_missing_tenant(
    client: TestClient, two_tenants
) -> None:  # type: ignore[no-untyped-def]
    assert client.get("/api/v1/auth/me").status_code == 401
    token = _login(client, "alpha", "creator@alpha.example.com").json()["access_token"]
    no_tenant = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert no_tenant.status_code == 400


def test_invalid_tenant_selector_is_rejected(client: TestClient) -> None:
    resp = client.post(
        LOGIN,
        json={"email": "a@b.example.com", "password": PASSWORD},
        headers={"X-Tenant-Slug": "../../etc"},
    )
    assert resp.status_code == 400


def test_logout_revokes_the_session(client: TestClient, two_tenants) -> None:  # type: ignore[no-untyped-def]
    token = _login(client, "alpha", "creator@alpha.example.com").json()["access_token"]
    headers = {"Authorization": f"Bearer {token}", "X-Tenant-Slug": "alpha"}
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_deactivated_membership_loses_access_immediately(
    client: TestClient, two_tenants, owner_engine
) -> None:  # type: ignore[no-untyped-def]
    from sqlalchemy import text

    token = _login(client, "alpha", "creator@alpha.example.com").json()["access_token"]
    with owner_engine.begin() as conn:
        conn.execute(
            text("SELECT set_config('app.tenant_id', :t, true)"),
            {"t": str(two_tenants["alpha"])},
        )
        conn.execute(
            text("UPDATE tenant_memberships SET is_active = false WHERE user_id = :u"),
            {"u": two_tenants["creator"]},
        )
    resp = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}", "X-Tenant-Slug": "alpha"}
    )
    assert resp.status_code == 403


def test_login_is_rate_limited_per_email_and_tenant(client: TestClient, two_tenants) -> None:  # type: ignore[no-untyped-def]
    for _ in range(5):
        assert (
            _login(
                client, "alpha", "creator@alpha.example.com", password="wrong-password-xx"
            ).status_code
            == 401
        )
    blocked = _login(client, "alpha", "creator@alpha.example.com")
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


def test_responses_carry_security_headers(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Cache-Control"] == "no-store"
