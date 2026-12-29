"""Fixture seeding helpers. They run as the schema owner and set tenant context explicitly."""

from __future__ import annotations

import uuid

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.core.security import hash_password

TEST_BCRYPT_ROUNDS = 10


def seed_tenant(engine: Engine, slug: str) -> uuid.UUID:
    tenant_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenants (id, slug, name) VALUES (:id, :slug, :name)"),
            {"id": tenant_id, "slug": slug, "name": slug.title()},
        )
    return tenant_id


def seed_user(
    engine: Engine,
    *,
    email: str,
    password: str,
    tenant_id: uuid.UUID | None,
    role: str = "VIEWER",
    active_membership: bool = True,
    user_active: bool = True,
) -> uuid.UUID:
    user_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, email, name, password_hash, is_active) "
                "VALUES (:id, :email, :name, :hash, :active)"
            ),
            {
                "id": user_id,
                "email": email,
                "name": email.split("@")[0],
                "hash": hash_password(password, TEST_BCRYPT_ROUNDS),
                "active": user_active,
            },
        )
        if tenant_id is not None:
            conn.execute(
                text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant_id)}
            )
            conn.execute(
                text(
                    "INSERT INTO tenant_memberships (id, tenant_id, user_id, role, is_active) "
                    "VALUES (:id, :tenant, :user, CAST(:role AS membership_role), :active)"
                ),
                {
                    "id": uuid.uuid4(),
                    "tenant": tenant_id,
                    "user": user_id,
                    "role": role,
                    "active": active_membership,
                },
            )
    return user_id
