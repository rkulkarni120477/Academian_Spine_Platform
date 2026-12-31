"""Tenant-bound transactions. Authentication/membership resolution is Phase D."""

from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import dataclass

import sqlalchemy as sa
from sqlalchemy.engine import URL, Engine
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class TenantContext:
    """Only server-resolved, authenticated context may reach this boundary."""

    tenant_id: uuid.UUID
    actor_id: uuid.UUID | None = None

    def __post_init__(self):
        if not isinstance(self.tenant_id, uuid.UUID) or (
            self.actor_id is not None and not isinstance(self.actor_id, uuid.UUID)
        ):
            raise ValueError("Tenant/actor context must contain validated UUIDs")


class TenantSession(Session):
    def __init__(self, *args, scope: TenantContext, **kwargs):
        if not isinstance(scope, TenantContext):
            raise ValueError("Explicit server-resolved tenant context is required")
        self._scope = scope
        super().__init__(*args, **kwargs)


@sa.event.listens_for(TenantSession, "after_begin")
def establish_context(session, transaction, connection):
    role = (
        connection.execute(
            sa.text("""
        SELECT rolsuper,rolbypassrls,rolcreaterole,rolcreatedb,rolreplication,
          pg_has_role(current_user,'spine_schema_owner','MEMBER') AS owns_schema,
          pg_has_role(current_user,'spine_api','MEMBER') AS api_role,
          pg_has_role(current_user,'spine_worker','MEMBER') AS worker_role,
          pg_has_role(current_user,'spine_human_approver','MEMBER') AS human_role,
          pg_has_role(current_user,'spine_reference_importer','MEMBER') AS importer_role
        FROM pg_roles WHERE rolname=current_user
    """)
        )
        .mappings()
        .one()
    )
    unsafe = any(
        role[key]
        for key in [
            "rolsuper",
            "rolbypassrls",
            "rolcreaterole",
            "rolcreatedb",
            "rolreplication",
            "owns_schema",
            "importer_role",
        ]
    )
    distinct_role = sum(role[key] for key in ["api_role", "worker_role", "human_role"]) == 1
    if unsafe or not distinct_role:
        raise RuntimeError("Tenant sessions require a non-owner, non-bypass runtime role")
    connection.execute(
        sa.text("""
        SELECT set_config('app.tenant_id',:tenant,true),set_config('app.actor_id',:actor,true)
    """),
        {
            "tenant": str(session._scope.tenant_id),
            "actor": str(session._scope.actor_id) if session._scope.actor_id else "",
        },
    )


def engine_from_secret(secret_arn: str, ca_file: str) -> Engine:
    """Resolve credentials at runtime, require verified TLS, never print secrets."""
    import boto3

    match = re.fullmatch(
        r"arn:(aws|aws-us-gov|aws-cn):secretsmanager:([a-z0-9-]+):[0-9]{12}:secret:[A-Za-z0-9/_+=.@-]+",
        secret_arn,
    )
    if not match or not ca_file:
        raise ValueError("Secrets Manager ARN and TLS CA file are required")
    response = boto3.client("secretsmanager", region_name=match.group(2)).get_secret_value(
        SecretId=secret_arn
    )
    secret = json.loads(response["SecretString"])
    url = URL.create(
        "postgresql+psycopg",
        username=secret["username"],
        password=secret["password"],
        host=secret["host"],
        port=int(secret.get("port", 5432)),
        database=secret["dbname"],
        query={"sslmode": "verify-full", "sslrootcert": ca_file},
    )
    return sa.create_engine(url, pool_pre_ping=True, hide_parameters=True)


def migration_engine_from_environment() -> Engine:
    return engine_from_secret(
        os.environ["SPINE_MIGRATION_SECRET_ARN"], os.environ["SPINE_DB_CA_FILE"]
    )
