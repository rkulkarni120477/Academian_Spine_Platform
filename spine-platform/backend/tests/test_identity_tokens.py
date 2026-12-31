import json
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from spine_platform.auth.config import AuthConfig
from spine_platform.auth.permissions import custom_capabilities, system_capabilities
from spine_platform.auth.tokens import (
    CognitoKeys,
    IdentityUnavailable,
    InvalidIdentity,
    TokenVerifier,
)

CONFIG = AuthConfig(
    "us-east-1",
    "us-east-1_TestPool",
    "testclient",
    "api.example.invalid",
    "tenants.example.invalid",
)
TENANT = uuid.UUID("10000000-0000-4000-8000-000000000001")


def claims(**overrides):
    now = int(time.time())
    values = {
        "iss": CONFIG.issuer,
        "sub": "opaque-subject-for-synthetic-identity",
        "exp": now + 300,
        "iat": now,
        "auth_time": now - 10,
        "token_use": "access",
        "client_id": CONFIG.client_id,
        "scope": CONFIG.required_scope,
        "origin_jti": "synthetic-refresh-family",
        "custom:tenant_ids": [str(TENANT)],
    }
    values.update(overrides)
    return values


def token(key, values=None, headers=None):
    return jwt.encode(
        claims() if values is None else values,
        key,
        algorithm="RS256",
        headers={"kid": "test-key", **(headers or {})},
    )


def verifier(key):
    return TokenVerifier(
        CONFIG, SimpleNamespace(get_signing_key=lambda kid: SimpleNamespace(key=key.public_key()))
    )


def test_access_token_and_json_tenant_claim(signing_key):
    instance = verifier(signing_key)
    result = instance.verify(token(signing_key))
    assert result.tenant_ids == (TENANT,)
    assert len(result.family_hash) == 64
    assert "synthetic-refresh-family" not in repr(result)
    second = instance.verify(
        token(
            signing_key,
            claims(
                **{
                    "custom:tenant_ids": json.dumps([str(TENANT)]),
                    "role": "ADMIN",
                    "cognito:groups": ["ADMIN"],
                }
            ),
        )
    )
    assert second == result  # JWT role claims cannot grant application privileges.


@pytest.mark.parametrize(
    "change",
    [
        {"iss": "https://wrong.invalid/pool"},
        {"client_id": "wrong"},
        {"token_use": "id"},
        {"exp": 1},
        {"iat": 9999999999},
        {"auth_time": 9999999999},
        {"sub": ""},
        {"origin_jti": ""},
        {"scope": "openid"},
        {"scope": [CONFIG.required_scope]},
        {"aud": "https://wrong.invalid"},
        {"custom:tenant_ids": []},
        {"custom:tenant_ids": ["bad-id"]},
        {"custom:tenant_ids": [str(TENANT)] * 65},
        {"custom:tenant_ids": [str(TENANT), str(TENANT)]},
        {"custom:tenant_ids": {}},
        {"exp": "9999999999"},
        {"iat": True},
        {"custom:tenant_ids": [1]},
    ],
)
def test_reject_claims(signing_key, change):
    with pytest.raises(InvalidIdentity):
        verifier(signing_key).verify(token(signing_key, claims(**change)))


@pytest.mark.parametrize("name", list(claims()))
def test_reject_missing_required_claim(signing_key, name):
    values = claims()
    del values[name]
    with pytest.raises(InvalidIdentity):
        verifier(signing_key).verify(token(signing_key, values))


@pytest.mark.parametrize(
    "headers",
    [
        {"jku": "https://attacker.invalid"},
        {"x5u": "https://attacker.invalid"},
        {"jwk": {}},
        {"crit": ["custom"]},
        {"kid": ""},
    ],
)
def test_reject_header_instructions(signing_key, headers):
    with pytest.raises(InvalidIdentity):
        verifier(signing_key).verify(token(signing_key, headers=headers))


def test_reject_unsigned_wrong_algorithm_signature_and_malformed(signing_key):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    values = [
        "malformed",
        "a" * 16385,
        token(other),
        jwt.encode(claims(), "synthetic-test-only", algorithm="HS256", headers={"kid": "test-key"}),
        jwt.encode(claims(), None, algorithm="none", headers={"kid": "test-key"}),
    ]
    for value in values:
        with pytest.raises(InvalidIdentity):
            verifier(signing_key).verify(value)


def test_jwks_rotation_cache_and_fixed_endpoint(signing_key, monkeypatch):
    key2 = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    keys = []
    for kid, key in [("test-key", signing_key), ("rotated", key2)]:
        keys.append(
            {
                **json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key())),
                "kid": kid,
                "use": "sig",
                "alg": "RS256",
            }
        )
    requests = []
    replies = [{"keys": keys[:1]}, {"keys": keys}]
    client_type = httpx.Client

    def reply(request):
        requests.append(request)
        return httpx.Response(200, json=replies.pop(0))

    def client(**kwargs):
        assert kwargs == {"timeout": 3, "follow_redirects": False, "trust_env": False}
        return client_type(transport=httpx.MockTransport(reply), **kwargs)

    monkeypatch.setattr("spine_platform.auth.tokens.httpx.Client", client)
    cache = CognitoKeys(CONFIG)
    instance = TokenVerifier(CONFIG, cache)
    instance.verify(token(signing_key))
    instance.verify(token(signing_key))
    assert len(requests) == 1
    cache._last_fetch -= 2
    instance.verify(token(key2, headers={"kid": "rotated"}))
    assert len(requests) == 2
    assert all(str(r.url) == CONFIG.issuer + "/.well-known/jwks.json" for r in requests)
    assert all("authorization" not in r.headers for r in requests)
    with pytest.raises(IdentityUnavailable):
        instance.verify(token(signing_key, headers={"kid": "unknown"}))
    instance.verify(token(signing_key))  # Unknown kid cannot destroy a valid cached set.


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(302, headers={"location": "https://attacker.invalid"}),
        httpx.Response(500),
        httpx.Response(200, content=b"x" * 65537),
        httpx.Response(200, json={"keys": []}),
        httpx.Response(200, json={"keys": [{"kty": "oct"}]}),
    ],
)
def test_jwks_failure_is_closed(response, monkeypatch, signing_key):
    client_type = httpx.Client
    monkeypatch.setattr(
        "spine_platform.auth.tokens.httpx.Client",
        lambda **kw: client_type(transport=httpx.MockTransport(lambda _: response), **kw),
    )
    with pytest.raises(IdentityUnavailable):
        TokenVerifier(CONFIG).verify(token(signing_key))


def test_system_capability_parity_and_custom_boundaries():
    golden = json.loads(
        (Path(__file__).resolve().parents[2] / "parity/golden/contract.json").read_text()
    )
    # Target-only capabilities (not in the reference golden) and their intended roles.
    target_only = {
        "spines.validate": {"CREATOR", "SME_REVIEWER", "ADMIN"},
        "spines.audit_read": {"CREATOR", "ADMIN"},
        "approvals.read": {"CREATOR", "ADMIN"},
        "approvals.decide": {"CREATOR", "ADMIN"},
        "usmo.concept_propose": {"CREATOR", "ADMIN"},
        "usmo.concept_decide": {"SME_REVIEWER", "ADMIN"},
        "usmo.alignment_propose": {"CREATOR", "ADMIN"},
        "usmo.alignment_decide": {"SME_REVIEWER", "ADMIN"},
        # Intentional divergence (reference route rule): CREATOR and SME_REVIEWER may read
        # catalogue versions so they can align concepts.
        "catalogs.read": {"CREATOR", "SME_REVIEWER", "ADMIN"},
    }
    for role in ["CREATOR", "SME_REVIEWER", "ADMIN", "VIEWER"]:
        expected = golden["capability_matrix"][role + ":active"]
        reference_part = system_capabilities(role) - set(target_only)
        # Intentional divergence (reference route rule): ADMIN may open the review queue.
        if role == "ADMIN":
            reference_part -= {"reviews.list_assigned"}

        golden_part = {code for code, allowed in expected.items() if allowed} - set(target_only)
        assert reference_part == golden_part
        for code, roles in target_only.items():
            assert (code in system_capabilities(role)) == (role in roles)
    all_codes = set(golden["capability_matrix"]["ADMIN:active"])
    for role in ["CREATOR", "SME_REVIEWER", "VIEWER"]:
        effective = custom_capabilities(role, role, all_codes, True)
        assert effective <= system_capabilities(role)
        assert not any(code.startswith("admin.") for code in effective)
        assert not effective & {
            "spines.publish",
            "spines.delete",
            "spines.assign_sme",
            "users.list_sme_directory",
        }
        assert not custom_capabilities(role, role, all_codes, False)
    assert not custom_capabilities("ADMIN", "ADMIN", all_codes, True)
    assert not custom_capabilities("CREATOR", "VIEWER", all_codes, True)


def test_configuration_rejects_identity_bridges(monkeypatch):
    monkeypatch.setenv("SPINE_BOOTSTRAP_PASSWORD", "synthetic-rejected-setting")
    with pytest.raises(ValueError, match="forbidden"):
        AuthConfig.from_environment()


@pytest.mark.parametrize(
    "change",
    [
        {"pool_id": "other_pool"},
        {"region": "https://evil"},
        {"api_host": "localhost:8000"},
        {"api_host": "one.tenants.example.invalid"},
        {"tenant_domain": "*.example.invalid"},
    ],
)
def test_configuration_fixed_trust_roots(change):
    from dataclasses import asdict

    with pytest.raises(ValueError):
        AuthConfig(**{**asdict(CONFIG), **change})
