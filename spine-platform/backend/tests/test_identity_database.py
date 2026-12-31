import hashlib
import uuid

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError
from test_identity_tokens import CONFIG, claims, token, verifier
from test_tenancy import USER_A, USER_B, A, B, fixture_row, runtime, scope, seed

from spine_platform.auth.permissions import (
    Actor,
    can_decide_review,
    can_mutate_spine,
    can_read_review,
    can_read_spine,
    system_capabilities,
)
from spine_platform.auth.service import AuthService
from spine_platform.db.models import Base, TenantMembership
from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.main import create_app, protected

SUBJECT = "opaque-cognito-subject-longer-than-36-characters-synthetic"
SUBJECT_B = "other-opaque-cognito-subject-synthetic"


@pytest.fixture
def identity_api(database, signing_key):
    seed(database)
    with database.begin() as conn:
        conn.exec_driver_sql("SET LOCAL ROLE spine_schema_owner")
        for tenant, user, sub, slug in [
            (A, USER_A, SUBJECT, "alpha"),
            (B, USER_B, SUBJECT_B, "beta"),
        ]:
            scope(conn, tenant)
            conn.execute(
                sa.text("UPDATE users SET cognito_sub=:sub WHERE id=:id"), {"sub": sub, "id": user}
            )
            conn.execute(
                sa.text("UPDATE tenants SET slug=:slug WHERE id=:id"), {"slug": slug, "id": tenant}
            )
    engine = runtime(database)
    service = AuthService(CONFIG, verifier(signing_key), engine)
    app = create_app(service=service)

    @app.get("/test-capability")
    @protected("spines.create")
    def create_spine():
        return {"allowed": True}

    @app.get("/test-unmarked")
    def unmarked():
        pytest.fail("Unmarked route must remain denied even for valid tokens")

    with TestClient(app, base_url="https://" + CONFIG.api_host) as client:
        try:
            yield client, service
        finally:
            engine.dispose()


def headers(key, *, tenant=A, subject=SUBJECT, family="family-one", tenants=None):
    return {
        "Authorization": "Bearer "
        + token(
            key,
            claims(
                **{
                    "sub": subject,
                    "origin_jti": family,
                    "custom:tenant_ids": [str(t) for t in (tenants or [A, B])],
                    "role": "ADMIN",
                    "cognito:groups": ["ADMIN"],
                }
            ),
        ),
        **({"X-Tenant-Id": str(tenant)} if tenant is not None else {}),
    }


def owner_update(database, statement, **params):
    with database.begin() as conn:
        conn.exec_driver_sql("SET LOCAL ROLE spine_schema_owner")
        scope(conn, A)
        conn.execute(sa.text(statement), params)


def test_verified_identity_and_deny_default(identity_api, signing_key):
    client, _ = identity_api
    h = headers(signing_key)
    response = client.get("/api/v1/me", headers=h)
    assert response.status_code == 200
    assert response.json() == {
        "user_id": str(USER_A),
        "name": "Fixture user",
        "email": f"{USER_A}@example.invalid",
        "role": "CREATOR",
        "is_active": True,
    }
    assert response.headers["cache-control"] == "no-store"
    assert client.get("/test-capability", headers=h).status_code == 200
    assert client.get("/test-unmarked", headers=h).status_code == 401
    assert (
        client.post("/api/v1/auth/login", json={"email": "x", "password": "x"}).status_code == 404
    )
    assert client.post("/api/v1/auth/change-password").status_code == 404
    assert client.get("/api/v1/me", headers={"X-Dev-User-Id": str(USER_A)}).status_code == 401
    assert client.get("/api/v1/me", cookies={"access_token": h["Authorization"]}).status_code == 401


@pytest.mark.parametrize(
    "host,tenant,subject,expected",
    [
        (CONFIG.api_host, None, SUBJECT, 403),
        (CONFIG.api_host, B, SUBJECT, 403),
        (CONFIG.api_host, B, SUBJECT_B, 200),
        ("alpha." + CONFIG.tenant_domain, None, SUBJECT, 200),
        ("alpha." + CONFIG.tenant_domain, B, SUBJECT_B, 403),
        ("beta." + CONFIG.tenant_domain, None, SUBJECT, 403),
        ("attacker.invalid", A, SUBJECT, 403),
        ("alpha." + CONFIG.tenant_domain + ".attacker.invalid", A, SUBJECT, 403),
        ("deep.alpha." + CONFIG.tenant_domain, A, SUBJECT, 403),
    ],
)
def test_host_header_and_database_membership(
    identity_api, signing_key, host, tenant, subject, expected
):
    client, _ = identity_api
    assert (
        client.get(
            "/api/v1/me",
            headers={**headers(signing_key, tenant=tenant, subject=subject), "Host": host},
        ).status_code
        == expected
    )


def test_invalid_selection_and_untrusted_forwarding(identity_api, signing_key):
    client, _ = identity_api
    for tenant in ["invalid", str(uuid.uuid4())]:
        assert (
            client.get(
                "/api/v1/me", headers={**headers(signing_key), "X-Tenant-Id": tenant}
            ).status_code
            == 403
        )
    assert (
        client.get("/api/v1/me", headers=headers(signing_key, tenant=B, tenants=[A])).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/me",
            headers={
                **headers(signing_key, tenant=None),
                "X-Forwarded-Host": "alpha." + CONFIG.tenant_domain,
                "X-Dev-Role": "ADMIN",
            },
        ).status_code
        == 403
    )
    h = list(headers(signing_key).items())
    for duplicate in [
        ("X-Tenant-Id", str(B)),
        ("Authorization", "Bearer fake"),
        ("Host", "attacker.invalid"),
    ]:
        base = h + ([("Host", CONFIG.api_host)] if duplicate[0] == "Host" else [])
        assert client.get("/api/v1/me", headers=base + [duplicate]).status_code in {401, 403}


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE users SET is_active=false WHERE id=:user",
        "UPDATE tenant_memberships SET is_active=false WHERE user_id=:user",
        "UPDATE tenants SET is_active=false WHERE id=:tenant",
    ],
)
def test_deactivation_effective_on_next_request(database, identity_api, signing_key, statement):
    client, _ = identity_api
    h = headers(signing_key)
    assert client.get("/api/v1/me", headers=h).status_code == 200
    owner_update(database, statement, user=USER_A, tenant=A)
    assert client.get("/api/v1/me", headers=h).status_code == 403


def test_database_role_changes_override_global_and_token_roles(database, identity_api, signing_key):
    client, _ = identity_api
    h = headers(signing_key)
    owner_update(database, "UPDATE users SET role='ADMIN' WHERE id=:id", id=USER_A)
    owner_update(
        database, "UPDATE tenant_memberships SET role='VIEWER' WHERE user_id=:id", id=USER_A
    )
    response = client.get("/api/v1/me", headers=h)
    assert response.json()["role"] == "VIEWER"
    assert client.get("/test-capability", headers=h).status_code == 403
    owner_update(
        database, "UPDATE tenant_memberships SET role='CREATOR' WHERE user_id=:id", id=USER_A
    )
    assert client.get("/test-capability", headers=h).status_code == 200


def test_custom_assignment_is_live_and_fail_closed(database, identity_api, signing_key):
    client, _ = identity_api
    role_id = uuid.uuid4()
    with database.begin() as conn:
        conn.exec_driver_sql("SET LOCAL ROLE spine_schema_owner")
        scope(conn, A)
        for name, overrides in [
            (
                "custom_roles",
                {
                    "id": role_id,
                    "name": "Restricted creator",
                    "base_system_role": "CREATOR",
                    "is_active": True,
                },
            ),
            (
                "custom_role_assignments",
                {"user_id": USER_A, "custom_role_id": role_id, "is_active": True},
            ),
            (
                "custom_role_permissions",
                {"custom_role_id": role_id, "permission_code": "spines.create"},
            ),
            (
                "custom_role_permissions",
                {"custom_role_id": role_id, "permission_code": "spines.publish"},
            ),
        ]:
            table = Base.metadata.tables[name]
            conn.execute(table.insert(), fixture_row(table, tenant_id=A, **overrides))
    h = headers(signing_key)
    assert client.get("/test-capability", headers=h).status_code == 200
    _, service = identity_api
    actor, _ = service.authenticate(
        h["Authorization"].split()[1], host=CONFIG.api_host, tenant_header=str(A)
    )
    assert actor.capabilities == {"spines.create"}
    owner_update(database, "UPDATE custom_roles SET is_active=false WHERE id=:id", id=role_id)
    assert client.get("/test-capability", headers=h).status_code == 403
    assert client.get("/api/v1/me", headers=h).status_code == 200
    owner_update(database, "UPDATE custom_roles SET is_active=true WHERE id=:id", id=role_id)
    owner_update(
        database, "UPDATE custom_role_assignments SET is_active=false WHERE user_id=:id", id=USER_A
    )
    assert client.get("/test-capability", headers=h).status_code == 403


def test_logout_revokes_family_across_tenants_without_affecting_other_sessions(
    database,
    identity_api,
    signing_key,
):
    client, _ = identity_api
    with database.begin() as conn:
        conn.exec_driver_sql("SET LOCAL ROLE spine_schema_owner")
        scope(conn, B)
        conn.execute(
            sa.insert(TenantMembership), {"tenant_id": B, "user_id": USER_A, "role": "VIEWER"}
        )
    h = headers(signing_key)
    assert client.get("/api/v1/me", headers=headers(signing_key, tenant=B)).status_code == 200
    response = client.post("/api/v1/auth/logout", headers=h)
    assert response.status_code == 204 and not response.content
    for tenant in [A, B]:
        assert (
            client.get("/api/v1/me", headers=headers(signing_key, tenant=tenant)).status_code == 401
        )
    assert (
        client.get("/api/v1/me", headers=headers(signing_key, family="fresh-family")).status_code
        == 200
    )
    assert (
        client.get(
            "/api/v1/me", headers=headers(signing_key, tenant=B, subject=SUBJECT_B)
        ).status_code
        == 200
    )
    with database.connect() as conn:
        rows = conn.execute(
            sa.text("SELECT user_id,family_hash FROM identity_token_revocations")
        ).all()
        assert rows == [
            (USER_A, hashlib.sha256((CONFIG.issuer + "\0family-one").encode()).hexdigest())
        ]


def test_unknown_subject_never_autolinks_by_email(database, identity_api, signing_key):
    client, _ = identity_api
    h = headers(signing_key, subject="unprovisioned-subject")
    assert client.get("/api/v1/me", headers=h).status_code == 403
    with database.connect() as conn:
        assert conn.scalar(sa.text("SELECT count(*) FROM users")) == 2


@pytest.mark.parametrize("username", ["test_api", "test_worker", "test_human", "test_importer"])
def test_private_identity_store_has_no_direct_runtime_privileges(database, identity_api, username):
    engine = runtime(database, username)
    try:
        with engine.connect() as conn, pytest.raises(DBAPIError):
            conn.execute(sa.text("SELECT * FROM identity_token_revocations"))
        if username != "test_api":
            with engine.connect() as conn, pytest.raises(DBAPIError):
                conn.execute(
                    sa.text("SELECT public.cognito_session_active(:sub,:hash)"),
                    {"sub": SUBJECT, "hash": "0" * 64},
                )
    finally:
        engine.dispose()


def test_revocation_functions_validate_actor_and_tenant(database, identity_api):
    _, service = identity_api
    with TenantSession(service.engine, scope=TenantContext(A, USER_B)) as session:
        with pytest.raises(DBAPIError):
            session.execute(
                sa.text("SELECT public.revoke_cognito_session(:sub,:hash)"),
                {"sub": SUBJECT, "hash": "0" * 64},
            )
    with service.engine.connect() as conn:
        assert (
            conn.scalar(
                sa.text("SELECT public.cognito_session_active(:sub,:hash)"),
                {"sub": SUBJECT, "hash": "0" * 64},
            )
            is False
        )


@pytest.mark.parametrize("role", ["CREATOR", "SME_REVIEWER", "ADMIN", "VIEWER"])
def test_resource_policy_preserves_reference_roles(role):
    actor = Actor(
        USER_A, A, "alpha", "Test", "test@example.invalid", role, system_capabilities(role)
    )
    for status in ["DRAFT", "IN_REVIEW", "APPROVED", "PUBLISHED"]:
        assert can_read_spine(
            actor, tenant_id=A, owner_id=USER_A, assigned_sme_id=USER_A, status=status
        ) == (
            role in {"CREATOR", "ADMIN"}
            or (role == "SME_REVIEWER" and status != "DRAFT")
            or (role == "VIEWER" and status == "PUBLISHED")
        )
        assert not can_read_spine(
            actor, tenant_id=B, owner_id=USER_A, assigned_sme_id=USER_A, status=status
        )
    assert can_decide_review(actor, tenant_id=A, reviewer_id=USER_A) == (role == "SME_REVIEWER")
    assert not can_decide_review(actor, tenant_id=A, reviewer_id=USER_B)
    assert can_mutate_spine(actor, tenant_id=A, owner_id=USER_B) == (role == "ADMIN")
    assert can_mutate_spine(actor, tenant_id=A, owner_id=USER_A) == (role in {"CREATOR", "ADMIN"})
    assert can_mutate_spine(
        actor, tenant_id=A, owner_id=USER_B, assigned_sme_id=USER_A, patch_rows=True
    ) == (role in {"SME_REVIEWER", "ADMIN"})
    assert can_read_review(
        actor, tenant_id=A, owner_id=USER_A, reviewer_id=USER_A, status="APPROVED"
    )
