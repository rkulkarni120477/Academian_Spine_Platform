import json
from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_identity_database import SUBJECT, SUBJECT_B
from test_identity_tokens import CONFIG, claims, token, verifier
from test_tenancy import USER_A, USER_B, A, B, runtime, scope, seed

from spine_platform.auth.onboarding import read_manifest, reconcile_existing_identities
from spine_platform.auth.service import AuthService
from spine_platform.auth.tokens import IdentityUnavailable
from spine_platform.main import create_app, protected


def manifest(tmp_path, entries=None):
    path = tmp_path / "synthetic-identities.json"
    if entries is None:
        entries = [
            {
                "user_id": str(USER_A),
                "cognito_sub": SUBJECT,
                "memberships": [{"tenant_id": str(A), "role": "CREATOR"}],
            },
            {
                "user_id": str(USER_B),
                "cognito_sub": SUBJECT_B,
                "memberships": [{"tenant_id": str(B), "role": "CREATOR"}],
            },
        ]
    path.write_text(json.dumps(entries), encoding="utf-8")
    return path


def test_onboarding_dry_run_then_idempotent_binding(database, tmp_path):
    seed(database)
    mappings = read_manifest(manifest(tmp_path))
    migrator = runtime(database, "test_migrator")
    try:
        assert reconcile_existing_identities(migrator, mappings) == 2
        with database.connect() as conn:
            count = conn.scalar(sa.text("SELECT count(*) FROM users WHERE cognito_sub IS NOT NULL"))
            assert count == 0
        assert reconcile_existing_identities(migrator, mappings, apply=True) == 2
        assert reconcile_existing_identities(migrator, mappings, apply=True) == 2
        with database.connect() as conn:
            assert set(conn.scalars(sa.text("SELECT cognito_sub FROM users"))) == {
                SUBJECT,
                SUBJECT_B,
            }
    finally:
        migrator.dispose()


def test_onboarding_runtime_cannot_write_and_drift_aborts_atomically(database, tmp_path):
    seed(database)
    mappings = read_manifest(manifest(tmp_path))
    api = runtime(database)
    migrator = runtime(database, "test_migrator")
    try:
        with pytest.raises(PermissionError):
            reconcile_existing_identities(api, mappings, apply=True)
        with database.begin() as conn:
            conn.exec_driver_sql("SET LOCAL ROLE spine_schema_owner")
            scope(conn, B)
            conn.execute(
                sa.text("UPDATE tenant_memberships SET role='VIEWER' WHERE user_id=:id"),
                {"id": USER_B},
            )
        with pytest.raises(ValueError, match="drift"):
            reconcile_existing_identities(migrator, mappings, apply=True)
        with database.connect() as conn:
            count = conn.scalar(sa.text("SELECT count(*) FROM users WHERE cognito_sub IS NOT NULL"))
            assert count == 0
    finally:
        api.dispose()
        migrator.dispose()


@pytest.mark.parametrize("extra", ["password", "password_hash", "email", "access_token"])
def test_onboarding_refuses_credentials_and_email_linking(tmp_path, extra):
    entry = {
        "user_id": str(USER_A),
        "cognito_sub": SUBJECT,
        extra: "synthetic-rejected",
        "memberships": [{"tenant_id": str(A), "role": "CREATOR"}],
    }
    with pytest.raises(ValueError, match="only"):
        read_manifest(manifest(tmp_path, [entry]))


def test_onboarding_refuses_duplicate_subjects(tmp_path):
    path = manifest(tmp_path)
    entries = json.loads(path.read_text())
    entries[1]["cognito_sub"] = SUBJECT
    with pytest.raises(ValueError, match="duplicate"):
        read_manifest(manifest(tmp_path, entries))


def test_missing_runtime_config_fails_closed(monkeypatch):
    monkeypatch.delenv("SPINE_COGNITO_REGION", raising=False)
    monkeypatch.setenv("SPINE_ENV", "local")
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/me").status_code == 401
        response = client.get("/api/v1/me", headers={"Authorization": "Bearer synthetic-token"})
        assert response.status_code == 503
        assert "synthetic-token" not in response.text
        assert response.headers["cache-control"] == "no-store"


def test_nonlocal_startup_requires_auth_configuration(monkeypatch):
    monkeypatch.setenv("SPINE_ENV", "production")
    monkeypatch.delenv("SPINE_COGNITO_REGION", raising=False)
    with pytest.raises(KeyError), TestClient(create_app()):
        pass


@pytest.mark.parametrize(
    "setting",
    [
        "ENABLE_DEV_IDENTITY_BRIDGE",
        "BOOTSTRAP_ADMIN_PASSWORD",
        "BOOTSTRAP_CREATOR_PASSWORD",
        "BOOTSTRAP_SME_PASSWORD",
        "BOOTSTRAP_VIEWER_PASSWORD",
    ],
)
def test_nonlocal_startup_refuses_legacy_authentication(monkeypatch, setting):
    monkeypatch.setenv("SPINE_ENV", "production")
    monkeypatch.setenv(setting, "synthetic-forbidden-setting")
    with pytest.raises(ValueError, match="forbidden"), TestClient(create_app()):
        pass


def test_no_bearer_token_or_provider_details_in_errors(signing_key):
    def unavailable(_):
        raise IdentityUnavailable("synthetic-provider-internal-details")

    service = AuthService(CONFIG, SimpleNamespace(verify=unavailable), None)
    with TestClient(create_app(service=service), base_url="https://" + CONFIG.api_host) as client:
        response = client.get("/api/v1/me", headers={"Authorization": "Bearer synthetic-token"})
        assert response.status_code == 503
        assert "synthetic" not in response.text
    service = AuthService(CONFIG, verifier(signing_key), None)
    with TestClient(create_app(service=service), base_url="https://" + CONFIG.api_host) as client:
        response = client.get("/api/v1/me", headers={"Authorization": "Bearer invalid"})
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"


def test_worker_credentials_are_not_browser_identity_authority(database, signing_key):
    engine = runtime(database, "test_worker")
    service = AuthService(CONFIG, verifier(signing_key), engine)
    try:
        with TestClient(
            create_app(service=service), base_url="https://" + CONFIG.api_host
        ) as client:
            response = client.get(
                "/api/v1/me",
                headers={
                    "Authorization": "Bearer " + token(signing_key, claims()),
                    "X-Tenant-Id": str(A),
                },
            )
            assert response.status_code == 503
    finally:
        engine.dispose()


def test_unknown_route_capabilities_rejected_at_registration():
    with pytest.raises(ValueError, match="Unknown"):
        protected("invented.capability")
