"""Explicit deployment configuration; no development identity or password fallback."""

import os
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class AuthConfig:
    region: str
    pool_id: str
    client_id: str
    api_host: str
    tenant_domain: str
    tenant_claim: str = "custom:tenant_ids"
    required_scope: str = "spine-api/access"

    def __post_init__(self):
        if not re.fullmatch(r"[a-z]{2}(?:-[a-z]+)+-\d", self.region):
            raise ValueError("Invalid Cognito region")
        if not re.fullmatch(re.escape(self.region) + r"_[A-Za-z0-9]+", self.pool_id):
            raise ValueError("Invalid Cognito user pool")
        if not re.fullmatch(r"[a-z0-9]{1,128}", self.client_id):
            raise ValueError("Invalid public client ID")
        for host in (self.api_host, self.tenant_domain):
            if not re.fullmatch(r"[a-z0-9]+(?:[.-][a-z0-9]+)+", host):
                raise ValueError("Exact lower-case DNS names are required")
        if self.api_host.endswith("." + self.tenant_domain):
            raise ValueError("API host must be outside the tenant hostname namespace")
        if not self.tenant_claim.startswith("custom:") or not self.required_scope.strip():
            raise ValueError("Signed tenant claim and API scope are required")

    @property
    def issuer(self):
        suffix = "amazonaws.com.cn" if self.region.startswith("cn-") else "amazonaws.com"
        return f"https://cognito-idp.{self.region}.{suffix}/{self.pool_id}"

    @classmethod
    def from_environment(cls):
        # These legacy authentication paths are forbidden, including in local builds.
        forbidden = (
            "DEV_AUTH_ENABLED",
            "DEV_IDENTITY_BRIDGE_ENABLED",
            "ENABLE_DEV_IDENTITY_BRIDGE",
            "BOOTSTRAP_ADMIN_PASSWORD",
            "BOOTSTRAP_CREATOR_PASSWORD",
            "BOOTSTRAP_SME_PASSWORD",
            "BOOTSTRAP_VIEWER_PASSWORD",
            "SPINE_DEV_AUTH_ENABLED",
            "SPINE_BOOTSTRAP_PASSWORD",
        )
        if any(os.environ.get(name) for name in forbidden):
            raise ValueError("Legacy identity bridges and bootstrap passwords are forbidden")
        return cls(
            **{
                field: os.environ["SPINE_" + env]
                for field, env in {
                    "region": "COGNITO_REGION",
                    "pool_id": "COGNITO_POOL_ID",
                    "client_id": "COGNITO_CLIENT_ID",
                    "api_host": "API_HOST",
                    "tenant_domain": "TENANT_DOMAIN",
                }.items()
            }
        )
