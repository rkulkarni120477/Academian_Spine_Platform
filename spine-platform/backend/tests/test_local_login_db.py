"""DB-backed local login (SPINE_ENV=local): real PostgreSQL, synthetic data only.

Covers the lookup function (migrations 0005 and 0006), tenant isolation of the issued token,
and the API role's least privilege on the credentials and membership tables.
"""

import uuid

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_tenancy import runtime

from spine_platform.auth.local import hash_password
from spine_platform.main import create_app

SECRET = "s" * 64
PASSWORD = "academian123"
TENANT_A = uuid.UUID("30000000-0000-4000-8000-00000000000a")
TENANT_B = uuid.UUID("30000000-0000-4000-8000-00000000000b")
MULTI = uuid.UUID("40000000-0000-4000-8000-000000000001")  # member of A and B
ONLY_A = uuid.UUID("40000000-0000-4000-8000-000000000002")  # member of A only
INACTIVE = uuid.UUID("40000000-0000-4000-8000-000000000003")  # membership inactive
DISABLED = uuid.UUID("40000000-0000-4000-8000-000000000004")  # user inactive
LOGIN = "/api/v1/auth/local/login"


@pytest.fixture
def seeded(database, monkeypatch):
    """Insert tenants, users, memberships and credentials as the owner (bypasses RLS)."""
    stored = hash_password(PASSWORD)
    with database.begin() as c:
        for tenant, slug in [(TENANT_A, "alpha"), (TENANT_B, "beta")]:
            c.execute(
                sa.text("INSERT INTO tenants (id, slug, name) VALUES (:id, :slug, :name)"),
                {"id": tenant, "slug": slug, "name": slug.title()},
            )
        for user, email, active in [
            (MULTI, "multi@local.invalid", True),
            (ONLY_A, "only-a@local.invalid", True),
            (INACTIVE, "inactive@local.invalid", True),
            (DISABLED, "disabled@local.invalid", False),
        ]:
            c.execute(
                sa.text(
                    "INSERT INTO users (id, email, name, role, cognito_sub, is_active) "
                    "VALUES (:id, :email, 'Synthetic', 'VIEWER', :sub, :active)"
                ),
                {"id": user, "email": email, "sub": str(user), "active": active},
            )
            c.execute(
                sa.text("INSERT INTO local_credentials (user_id, password_hash) VALUES (:u, :h)"),
                {"u": user, "h": stored},
            )
        memberships = [
            (TENANT_A, MULTI, "CREATOR", True),
            (TENANT_B, MULTI, "VIEWER", True),
            (TENANT_A, ONLY_A, "SME_REVIEWER", True),
            (TENANT_A, INACTIVE, "VIEWER", False),
            (TENANT_A, DISABLED, "VIEWER", True),
        ]
        for tenant, user, role, active in memberships:
            c.execute(
                sa.text(
                    "INSERT INTO tenant_memberships (tenant_id, user_id, role, is_active) "
                    "VALUES (:t, :u, :r, :a)"
                ),
                {"t": tenant, "u": user, "r": role, "a": active},
            )
        c.execute(sa.text("SELECT set_config('app.identity_function', 'on', true)"))
        c.execute(
            sa.text(
                "INSERT INTO tenant_user_roles (tenant_id, user_id, role) "
                "SELECT tenant_id, user_id, role FROM tenant_memberships ON CONFLICT DO NOTHING"
            )
        )
    api_url = runtime(database).url.render_as_string(hide_password=False)
    monkeypatch.setenv("SPINE_ENV", "local")
    monkeypatch.setenv("SPINE_LOCAL_DATABASE_URL", api_url)
    # TestClient sends Host: testserver; the token and request host must match this value.
    monkeypatch.setenv("SPINE_LOCAL_API_HOST", "testserver")
    return database


def login(client, email, password=PASSWORD):
    return client.post(LOGIN, json={"email": email, "password": password})


def test_single_tenant_login_returns_token_and_membership(seeded):
    client = TestClient(create_app())
    response = login(client, "only-a@local.invalid")
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "Bearer"
    assert body["tenants"] == [
        {
            "id": str(TENANT_A),
            "slug": "alpha",
            "name": "Alpha",
            "role": "SME_REVIEWER",
            "roles": ["SME_REVIEWER"],
        }
    ]


def test_multi_tenant_user_sees_only_active_memberships(seeded):
    client = TestClient(create_app())
    tenants = login(client, "multi@local.invalid").json()["tenants"]
    assert [t["slug"] for t in tenants] == ["alpha", "beta"]
    assert [t["role"] for t in tenants] == ["CREATOR", "VIEWER"]


def test_email_lookup_is_case_insensitive(seeded):
    client = TestClient(create_app())
    assert login(client, "ONLY-A@Local.Invalid").status_code == 200


@pytest.mark.parametrize(
    "email, password",
    [
        ("only-a@local.invalid", "wrong-password"),
        ("nobody@local.invalid", PASSWORD),
        ("disabled@local.invalid", PASSWORD),
    ],
)
def test_bad_password_unknown_and_disabled_users_get_one_response(seeded, email, password):
    client = TestClient(create_app())
    response = login(client, email, password)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert response.json()["error"]["message"] == "Email or password is incorrect"


def test_user_with_only_inactive_membership_gets_the_unknown_user_response(seeded):
    """No active membership means no lookup row, so the response matches an unknown user."""
    client = TestClient(create_app())
    response = login(client, "inactive@local.invalid")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_token_is_rejected_for_a_tenant_the_user_is_not_in(seeded):
    client = TestClient(create_app())
    token = login(client, "only-a@local.invalid").json()["access_token"]
    response = client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {token}", "X-Tenant-Id": str(TENANT_B)},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "TENANT_DENIED"


def test_token_works_for_the_member_tenant(seeded):
    client = TestClient(create_app())
    token = login(client, "only-a@local.invalid").json()["access_token"]
    response = client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {token}", "X-Tenant-Id": str(TENANT_A)},
    )
    assert response.status_code == 200
    assert response.json()["email"] == "only-a@local.invalid"


def test_api_role_cannot_read_credentials_directly(seeded):
    api = runtime(seeded)
    with api.connect() as c:
        with pytest.raises(sa.exc.ProgrammingError, match="permission denied"):
            c.execute(sa.text("SELECT password_hash FROM local_credentials")).all()


def test_api_role_cannot_read_memberships_without_tenant_context(seeded):
    api = runtime(seeded)
    with api.connect() as c:
        rows = c.execute(sa.text("SELECT tenant_id FROM tenant_memberships")).all()
    assert rows == []


def test_flag_does_not_let_the_api_role_see_other_tenants(seeded):
    """The login flag only applies to the schema owner; the API role must not gain access."""
    api = runtime(seeded)
    with api.begin() as c:
        c.execute(sa.text("SELECT set_config('app.local_login', 'on', true)"))
        rows = c.execute(sa.text("SELECT tenant_id FROM tenant_memberships")).all()
        slugs = c.execute(sa.text("SELECT slug FROM tenants")).all()
    assert rows == []
    assert slugs == []


def test_missing_local_database_url_fails_closed(seeded, monkeypatch):
    monkeypatch.delenv("SPINE_LOCAL_DATABASE_URL", raising=False)
    client = TestClient(create_app(), raise_server_exceptions=False)
    response = login(client, "only-a@local.invalid")
    assert response.status_code == 500
    assert "access_token" not in response.text


TENANTS = "/api/v1/auth/local/tenants"
INACTIVE_TENANT = uuid.UUID("30000000-0000-4000-8000-00000000000c")


def test_directory_lists_active_tenants_with_slug_and_name_only(seeded):
    with seeded.begin() as c:
        c.execute(
            sa.text("INSERT INTO tenants (id, slug, name, is_active) VALUES (:id, 'gamma', 'Gamma', false)"),
            {"id": INACTIVE_TENANT},
        )
    client = TestClient(create_app())
    response = client.get(TENANTS)
    assert response.status_code == 200
    tenants = response.json()["tenants"]
    # The migrated test database also has its own default tenant, so check membership of the list.
    assert {"slug": "alpha", "name": "Alpha"} in tenants
    assert {"slug": "beta", "name": "Beta"} in tenants
    assert all(set(t) == {"slug", "name"} for t in tenants)
    assert "gamma" not in [t["slug"] for t in tenants]


def test_directory_is_not_served_outside_database_mode(seeded, monkeypatch):
    monkeypatch.setenv("SPINE_AUTH_PROVIDER", "cognito")
    response = TestClient(create_app()).get(TENANTS)
    assert response.status_code == 404


def test_tenant_scoped_login_issues_a_token_for_that_tenant_only(seeded):
    client = TestClient(create_app())
    body = client.post(
        LOGIN, json={"email": "multi@local.invalid", "password": PASSWORD, "tenant": "beta"}
    ).json()
    assert [t["slug"] for t in body["tenants"]] == ["beta"]
    token = body["access_token"]
    allowed = client.get(
        "/api/v1/me", headers={"Authorization": f"Bearer {token}", "X-Tenant-Id": str(TENANT_B)}
    )
    assert allowed.status_code == 200
    refused = client.get(
        "/api/v1/me", headers={"Authorization": f"Bearer {token}", "X-Tenant-Id": str(TENANT_A)}
    )
    assert refused.status_code != 200


@pytest.mark.parametrize(
    "email, tenant",
    [
        ("multi@local.invalid", "nonexistent"),
        ("only-a@local.invalid", "beta"),  # real user, but not a member of beta
        ("disabled@local.invalid", "alpha"),
    ],
)
def test_wrong_tenant_gets_the_same_answer_as_a_wrong_password(seeded, email, tenant):
    client = TestClient(create_app())
    response = client.post(LOGIN, json={"email": email, "password": PASSWORD, "tenant": tenant})
    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Email or password is incorrect"


def test_tenant_must_be_a_string(seeded):
    client = TestClient(create_app())
    response = client.post(LOGIN, json={"email": "multi@local.invalid", "password": PASSWORD, "tenant": 7})
    assert response.status_code == 422
