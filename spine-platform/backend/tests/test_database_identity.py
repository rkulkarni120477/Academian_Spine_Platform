"""Database identity (SPINE_AUTH_PROVIDER=database, the default): tokens, multi-role, administration.

Real PostgreSQL, synthetic data only. Covers: opaque tokens stored as hashes, revocation and expiry,
several roles per member, the administration authority matrix, tenant isolation of administration,
the last-ADMIN rule, and the audit trail.
"""

import hashlib
import uuid

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_tenancy import runtime

from spine_platform.auth.database import database_enabled, provider
from spine_platform.auth.local import hash_password
from spine_platform.main import create_app

PASSWORD = "academian123"
ALPHA = uuid.UUID("30000000-0000-4000-8000-00000000000a")
BETA = uuid.UUID("30000000-0000-4000-8000-00000000000b")
SUPER = uuid.UUID("50000000-0000-4000-8000-000000000001")  # platform super administrator, no membership
ADMIN = uuid.UUID("50000000-0000-4000-8000-000000000002")  # ADMIN in alpha
OTHER_ADMIN = uuid.UUID("50000000-0000-4000-8000-000000000003")  # ADMIN in alpha
MULTI = uuid.UUID("50000000-0000-4000-8000-000000000004")  # CREATOR and SME_REVIEWER in alpha
VIEWER = uuid.UUID("50000000-0000-4000-8000-000000000005")  # VIEWER in alpha
BETA_ADMIN = uuid.UUID("50000000-0000-4000-8000-000000000006")  # ADMIN in beta only
LOGIN = "/api/v1/auth/local/login"
MEMBERS = "/api/v1/admin/users"

USERS = [
    (SUPER, "super@local.invalid"),
    (ADMIN, "admin@local.invalid"),
    (OTHER_ADMIN, "other-admin@local.invalid"),
    (MULTI, "multi@local.invalid"),
    (VIEWER, "viewer@local.invalid"),
    (BETA_ADMIN, "beta-admin@local.invalid"),
]
MEMBERSHIPS = [
    (ALPHA, ADMIN, ["ADMIN"]),
    (ALPHA, OTHER_ADMIN, ["ADMIN"]),
    (ALPHA, MULTI, ["CREATOR", "SME_REVIEWER"]),
    (ALPHA, VIEWER, ["VIEWER"]),
    (BETA, BETA_ADMIN, ["ADMIN"]),
]


@pytest.fixture
def identity(database, monkeypatch):
    stored = hash_password(PASSWORD)
    with database.begin() as c:
        for tenant, slug in [(ALPHA, "alpha"), (BETA, "beta")]:
            c.execute(
                sa.text("INSERT INTO tenants (id, slug, name) VALUES (:id, :slug, :name)"),
                {"id": tenant, "slug": slug, "name": slug.title()},
            )
        for user, email in USERS:
            c.execute(
                sa.text(
                    "INSERT INTO users (id, email, name, role, cognito_sub, is_active) "
                    "VALUES (:id, :email, 'Synthetic', 'VIEWER', :sub, true)"
                ),
                {"id": user, "email": email, "sub": str(user)},
            )
            c.execute(
                sa.text("INSERT INTO local_credentials (user_id, password_hash) VALUES (:u, :h)"),
                {"u": user, "h": stored},
            )
        for tenant, user, roles in MEMBERSHIPS:
            primary = next(r for r in ["ADMIN", "CREATOR", "SME_REVIEWER", "VIEWER"] if r in roles)
            c.execute(
                sa.text(
                    "INSERT INTO tenant_memberships (tenant_id, user_id, role, is_active) "
                    "VALUES (:t, :u, :r, true)"
                ),
                {"t": tenant, "u": user, "r": primary},
            )
            for role in roles:
                c.execute(
                    sa.text(
                        "INSERT INTO tenant_user_roles (tenant_id, user_id, role) VALUES (:t, :u, :r)"
                    ),
                    {"t": tenant, "u": user, "r": role},
                )
        c.execute(
            sa.text("INSERT INTO platform_roles (user_id, role) VALUES (:u, 'SUPER_ADMIN')"),
            {"u": SUPER},
        )
    monkeypatch.setenv("SPINE_ENV", "local")
    monkeypatch.setenv("SPINE_LOCAL_DATABASE_URL", runtime(database).url.render_as_string(hide_password=False))
    monkeypatch.delenv("SPINE_AUTH_PROVIDER", raising=False)
    return database


def login(client, email, tenant=None):
    body = {"email": email, "password": PASSWORD}
    if tenant is not None:
        body["tenant"] = tenant
    return client.post(LOGIN, json=body)


def headers(token, tenant):
    return {"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant)}


def test_default_provider_is_database_and_production_is_refused():
    assert provider({}) == "database"
    assert database_enabled({})
    with pytest.raises(ValueError):
        provider({"SPINE_ENV": "production"})
    with pytest.raises(ValueError):
        provider({"SPINE_AUTH_PROVIDER": "something-else"})


def test_token_is_opaque_and_only_its_hash_is_stored(identity):
    client = TestClient(create_app())
    token = login(client, "viewer@local.invalid").json()["access_token"]
    digest = hashlib.sha256(token.encode()).hexdigest()
    with identity.connect() as c:
        assert c.execute(
            sa.text("SELECT count(*) FROM identity_sessions WHERE token_hash = :h"), {"h": digest}
        ).scalar() == 1
        assert c.execute(
            sa.text("SELECT count(*) FROM identity_sessions WHERE token_hash = :raw"), {"raw": token}
        ).scalar() == 0
    assert client.get("/api/v1/me", headers=headers(token, ALPHA)).status_code == 200


def test_logout_revokes_the_token(identity):
    client = TestClient(create_app())
    token = login(client, "viewer@local.invalid").json()["access_token"]
    assert client.post("/api/v1/auth/logout", headers=headers(token, ALPHA)).status_code == 204
    assert client.get("/api/v1/me", headers=headers(token, ALPHA)).status_code == 401


def test_expired_token_is_refused(identity):
    client = TestClient(create_app())
    token = login(client, "viewer@local.invalid").json()["access_token"]
    with identity.begin() as c:
        c.execute(
            sa.text(
                "UPDATE identity_sessions SET expires_at = now() - interval '1 second' "
                "WHERE token_hash = :h"
            ),
            {"h": hashlib.sha256(token.encode()).hexdigest()},
        )
    assert client.get("/api/v1/me", headers=headers(token, ALPHA)).status_code == 401


def test_member_with_several_roles_gets_the_union_and_both_role_views(identity):
    client = TestClient(create_app())
    body = login(client, "multi@local.invalid", tenant="alpha").json()
    assert body["tenants"][0]["roles"] == ["CREATOR", "SME_REVIEWER"]
    token = body["access_token"]
    me = client.get("/api/v1/me", headers=headers(token, ALPHA)).json()
    assert me["roles"] == ["CREATOR", "SME_REVIEWER"]
    assert me["is_platform_admin"] is False
    assert client.get("/api/v1/spines", headers=headers(token, ALPHA)).status_code == 200


def test_tenant_scoped_login_cannot_reach_another_tenant(identity):
    client = TestClient(create_app())
    token = login(client, "multi@local.invalid", tenant="alpha").json()["access_token"]
    assert client.get("/api/v1/me", headers=headers(token, BETA)).status_code == 403


def test_unknown_tenant_in_login_gets_the_wrong_password_answer(identity):
    client = TestClient(create_app())
    response = login(client, "viewer@local.invalid", tenant="nowhere")
    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Email or password is incorrect"


def test_tenant_admin_cannot_grant_the_admin_role(identity):
    client = TestClient(create_app())
    token = login(client, "admin@local.invalid", tenant="alpha").json()["access_token"]
    response = client.post(
        MEMBERS,
        headers=headers(token, ALPHA),
        json={"email": "new@local.invalid", "name": "New", "password": "academian-new-1", "roles": ["ADMIN"]},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_tenant_admin_adds_a_member_with_tenant_roles_and_the_member_can_sign_in(identity):
    client = TestClient(create_app())
    token = login(client, "admin@local.invalid", tenant="alpha").json()["access_token"]
    created = client.post(
        MEMBERS,
        headers=headers(token, ALPHA),
        json={
            "email": "new.member@local.invalid",
            "name": "New Member",
            "password": "academian-new-1",
            "roles": ["CREATOR", "VIEWER"],
        },
    )
    assert created.status_code == 200
    listed = client.get(MEMBERS, headers=headers(token, ALPHA)).json()["items"]
    entry = next(item for item in listed if item["email"] == "new.member@local.invalid")
    assert entry["roles"] == ["CREATOR", "VIEWER"]
    assert entry["primary_role"] == "CREATOR"
    response = client.post(
        LOGIN, json={"email": "new.member@local.invalid", "password": "academian-new-1", "tenant": "alpha"}
    )
    assert response.status_code == 200
    assert response.json()["tenants"][0]["roles"] == ["CREATOR", "VIEWER"]


def test_tenant_admin_cannot_change_another_admin(identity):
    client = TestClient(create_app())
    token = login(client, "admin@local.invalid", tenant="alpha").json()["access_token"]
    response = client.put(
        f"{MEMBERS}/{OTHER_ADMIN}/roles", headers=headers(token, ALPHA), json={"roles": ["VIEWER"]}
    )
    assert response.status_code == 403


def test_tenant_admin_sets_tenant_roles_on_a_member(identity):
    client = TestClient(create_app())
    token = login(client, "admin@local.invalid", tenant="alpha").json()["access_token"]
    response = client.put(
        f"{MEMBERS}/{VIEWER}/roles",
        headers=headers(token, ALPHA),
        json={"roles": ["CREATOR", "SME_REVIEWER"]},
    )
    assert response.status_code == 200
    viewer_token = login(client, "viewer@local.invalid", tenant="alpha").json()["access_token"]
    assert client.get("/api/v1/me", headers=headers(viewer_token, ALPHA)).json()["roles"] == [
        "CREATOR",
        "SME_REVIEWER",
    ]


def test_tenant_admin_cannot_administer_another_tenant(identity):
    client = TestClient(create_app())
    token = login(client, "admin@local.invalid", tenant="alpha").json()["access_token"]
    assert client.get(MEMBERS, headers=headers(token, BETA)).status_code == 403


def test_super_administrator_grants_admin_in_any_tenant(identity):
    client = TestClient(create_app())
    body = login(client, "super@local.invalid").json()
    assert {"alpha", "beta"} <= {t["slug"] for t in body["tenants"]}
    token = body["access_token"]
    response = client.put(
        f"{MEMBERS}/{VIEWER}/roles", headers=headers(token, ALPHA), json={"roles": ["ADMIN", "VIEWER"]}
    )
    assert response.status_code == 200
    viewer_token = login(client, "viewer@local.invalid", tenant="alpha").json()["access_token"]
    assert "ADMIN" in client.get("/api/v1/me", headers=headers(viewer_token, ALPHA)).json()["roles"]


def test_super_administrator_holds_the_super_admin_role_in_every_tenant(identity):
    client = TestClient(create_app())
    body = login(client, "super@local.invalid").json()
    assert all(t["roles"] == ["SUPER_ADMIN"] or "SUPER_ADMIN" in t["roles"] for t in body["tenants"])
    assert all(t["role"] == "SUPER_ADMIN" for t in body["tenants"] if t["slug"] in {"alpha", "beta"})
    me = client.get("/api/v1/me", headers=headers(body["access_token"], BETA)).json()
    assert me["role"] == "SUPER_ADMIN"
    assert me["is_platform_admin"] is True


def test_super_admin_role_grants_full_content_access_in_any_tenant(identity):
    client = TestClient(create_app())
    token = login(client, "super@local.invalid").json()["access_token"]
    assert client.get("/api/v1/spines", headers=headers(token, ALPHA)).status_code == 200


def test_super_admin_role_cannot_be_assigned_inside_a_tenant(identity):
    client = TestClient(create_app())
    token = login(client, "admin@local.invalid", tenant="alpha").json()["access_token"]
    response = client.put(
        f"{MEMBERS}/{VIEWER}/roles", headers=headers(token, ALPHA), json={"roles": ["SUPER_ADMIN"]}
    )
    assert response.status_code == 422


def test_super_administrator_can_administer_a_tenant_without_membership(identity):
    client = TestClient(create_app())
    token = login(client, "super@local.invalid").json()["access_token"]
    assert client.get(MEMBERS, headers=headers(token, BETA)).status_code == 200


def test_last_admin_cannot_be_removed(identity):
    client = TestClient(create_app())
    token = login(client, "super@local.invalid").json()["access_token"]
    first = client.put(
        f"{MEMBERS}/{OTHER_ADMIN}/roles", headers=headers(token, ALPHA), json={"roles": ["VIEWER"]}
    )
    assert first.status_code == 200
    second = client.put(
        f"{MEMBERS}/{ADMIN}/roles", headers=headers(token, ALPHA), json={"roles": ["VIEWER"]}
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "CONFLICT"


def test_disabled_member_loses_access_to_that_tenant(identity):
    client = TestClient(create_app())
    admin_token = login(client, "admin@local.invalid", tenant="alpha").json()["access_token"]
    viewer_token = login(client, "viewer@local.invalid", tenant="alpha").json()["access_token"]
    response = client.post(
        f"{MEMBERS}/{VIEWER}/active", headers=headers(admin_token, ALPHA), json={"active": False}
    )
    assert response.status_code == 200
    assert client.get("/api/v1/me", headers=headers(viewer_token, ALPHA)).status_code == 401  # session no longer grants this tenant
    assert login(client, "viewer@local.invalid", tenant="alpha").status_code == 401


def test_password_reset_changes_the_sign_in(identity):
    client = TestClient(create_app())
    admin_token = login(client, "admin@local.invalid", tenant="alpha").json()["access_token"]
    response = client.post(
        f"{MEMBERS}/{VIEWER}/password", headers=headers(admin_token, ALPHA), json={"password": "academian-reset-2"}
    )
    assert response.status_code == 200
    assert login(client, "viewer@local.invalid").status_code == 401
    assert client.post(
        LOGIN, json={"email": "viewer@local.invalid", "password": "academian-reset-2"}
    ).status_code == 200


def test_admin_cannot_reset_another_admins_password(identity):
    client = TestClient(create_app())
    token = login(client, "admin@local.invalid", tenant="alpha").json()["access_token"]
    response = client.post(
        f"{MEMBERS}/{OTHER_ADMIN}/password", headers=headers(token, ALPHA), json={"password": "academian-reset-3"}
    )
    assert response.status_code == 403


def test_admin_writes_leave_an_audit_event_without_the_password(identity):
    client = TestClient(create_app())
    token = login(client, "admin@local.invalid", tenant="alpha").json()["access_token"]
    client.post(
        f"{MEMBERS}/{VIEWER}/password", headers=headers(token, ALPHA), json={"password": "academian-reset-4"}
    )
    with identity.connect() as c:
        row = c.execute(
            sa.text(
                "SELECT action, details::text FROM audit_events "
                "WHERE tenant_id = :t AND action = 'member.password_reset'"
            ),
            {"t": ALPHA},
        ).one()
    assert row.action == "member.password_reset"
    assert "academian-reset-4" not in row.details


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "bad-email", "name": "X", "password": "academian-new-1", "roles": ["VIEWER"]},
        {"email": "ok@local.invalid", "name": "X", "password": "short", "roles": ["VIEWER"]},
        {"email": "ok@local.invalid", "name": "X", "password": "academian-new-1", "roles": ["ROOT"]},
        {"email": "ok@local.invalid", "name": "X", "password": "academian-new-1", "roles": []},
    ],
)
def test_invalid_member_input_is_refused(identity, payload):
    client = TestClient(create_app())
    token = login(client, "admin@local.invalid", tenant="alpha").json()["access_token"]
    response = client.post(MEMBERS, headers=headers(token, ALPHA), json=payload)
    assert response.status_code == 422
