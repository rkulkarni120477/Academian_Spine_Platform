"""Fixed-issuer Cognito access-token validation using PyJWT's RS256 verifier."""

import hashlib
import json
import threading
import time
import uuid
from dataclasses import dataclass

import httpx
import jwt
from jwt import PyJWKClient, PyJWKClientConnectionError, PyJWKClientError

from .config import AuthConfig


class InvalidIdentity(Exception):
    pass


class IdentityUnavailable(Exception):
    pass


class CognitoKeys(PyJWKClient):
    """Cache for five minutes; refresh on rotation; bounded, fixed-origin HTTPS only."""

    def __init__(self, config: AuthConfig):
        super().__init__(config.issuer + "/.well-known/jwks.json", lifespan=300, timeout=3)
        self._lock = threading.Lock()
        self._last_fetch = float("-inf")

    def fetch_data(self):
        with self._lock:
            # Limit unknown-kid refresh amplification. Existing cached keys still work.
            if time.monotonic() - self._last_fetch < 1:
                raise PyJWKClientConnectionError("Key refresh temporarily unavailable")
            self._last_fetch = time.monotonic()
            try:
                with httpx.Client(timeout=3, follow_redirects=False, trust_env=False) as client:
                    with client.stream("GET", self.uri) as response:
                        response.raise_for_status()
                        data = bytearray()
                        for chunk in response.iter_bytes():
                            data.extend(chunk)
                            if len(data) > 65536:
                                raise ValueError("Oversized key set")
                result = json.loads(data)
                keys = result["keys"]
                if not isinstance(keys, list) or not 1 <= len(keys) <= 16:
                    raise ValueError("Invalid key set")
                kids = set()
                for key in keys:
                    if (
                        not isinstance(key, dict)
                        or key.get("kty") != "RSA"
                        or key.get("alg") != "RS256"
                        or key.get("use") != "sig"
                        or not isinstance(key.get("kid"), str)
                        or not key["kid"]
                        or key["kid"] in kids
                        or any(name in key for name in ("d", "p", "q", "dp", "dq", "qi"))
                    ):
                        raise ValueError("Invalid signing key")
                    kids.add(key["kid"])
                # Parse with the maintained library before caching provider data.
                jwt.PyJWKSet.from_dict(result)
                self.jwk_set_cache.put(result)
                return result
            except (httpx.HTTPError, jwt.PyJWTError, ValueError, KeyError, TypeError) as exc:
                raise PyJWKClientConnectionError("Signing keys unavailable") from exc


@dataclass(frozen=True)
class VerifiedIdentity:
    subject: str
    tenant_ids: tuple[uuid.UUID, ...]
    family_hash: str


class TokenVerifier:
    def __init__(self, config: AuthConfig, keys=None):
        self.config = config
        self.keys = keys if keys is not None else CognitoKeys(config)

    def verify(self, token: str) -> VerifiedIdentity:
        try:
            if len(token) > 16384:
                raise InvalidIdentity()
            header = jwt.get_unverified_header(token)
            if (
                header.get("alg") != "RS256"
                or not isinstance(header.get("kid"), str)
                or not 1 <= len(header["kid"]) <= 256
                or header.get("crit")
                or any(name in header for name in ("jku", "x5u", "jwk"))
            ):
                raise InvalidIdentity()
            key = self.keys.get_signing_key(header["kid"]).key
            claims = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                issuer=self.config.issuer,
                options={
                    "verify_aud": False,
                    "require": [
                        "exp",
                        "iat",
                        "auth_time",
                        "sub",
                        "iss",
                        "token_use",
                        "client_id",
                        "scope",
                        "origin_jti",
                        self.config.tenant_claim,
                    ],
                },
            )
            if (
                claims["token_use"] != "access"
                or claims["client_id"] != self.config.client_id
                or not isinstance(claims["scope"], str)
                or self.config.required_scope not in claims["scope"].split()
            ):
                raise InvalidIdentity()
            # Access tokens may opt into resource binding; if present it must match this API.
            if "aud" in claims and claims["aud"] != "https://" + self.config.api_host:
                raise InvalidIdentity()
            for name in ("exp", "iat", "auth_time"):
                if type(claims[name]) is not int:
                    raise InvalidIdentity()
            if claims["auth_time"] > claims["iat"] or claims["iat"] >= claims["exp"]:
                raise InvalidIdentity()
            for name in ("sub", "origin_jti"):
                if not isinstance(claims[name], str) or not 1 <= len(claims[name]) <= 256:
                    raise InvalidIdentity()
            tenants = claims[self.config.tenant_claim]
            if isinstance(tenants, str):
                tenants = json.loads(tenants)
            if not isinstance(tenants, list) or not 1 <= len(tenants) <= 64:
                raise InvalidIdentity()
            parsed = tuple(uuid.UUID(value) for value in tenants)
            if len(set(parsed)) != len(parsed):
                raise InvalidIdentity()
            family_hash = hashlib.sha256(
                (self.config.issuer + "\0" + claims["origin_jti"]).encode()
            ).hexdigest()
            return VerifiedIdentity(claims["sub"], parsed, family_hash)
        except PyJWKClientConnectionError as exc:
            raise IdentityUnavailable() from exc
        except (
            jwt.InvalidTokenError,
            PyJWKClientError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
        ) as exc:
            raise InvalidIdentity() from exc
