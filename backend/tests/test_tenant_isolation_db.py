"""Tenant isolation enforced by PostgreSQL row-level security.

These tests run as the runtime role (spine_app), so RLS applies. They prove that a
session bound to tenant A cannot read or write tenant B's rows, and that a session
with no tenant context sees nothing.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, ProgrammingError
from sqlalchemy.orm import sessionmaker

from tests.conftest import RUNTIME_URL, requires_db
from tests.helpers import seed_tenant, seed_user

pytestmark = requires_db


@pytest.fixture
def runtime_engine():  # type: ignore[no-untyped-def]
    engine = create_engine(RUNTIME_URL)
    yield engine
    engine.dispose()


def _count_memberships(engine, tenant_id: uuid.UUID | None) -> int:  # type: ignore[no-untyped-def]
    with engine.begin() as conn:
        if tenant_id is not None:
            conn.execute(
                text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant_id)}
            )
        return int(conn.execute(text("SELECT count(*) FROM tenant_memberships")).scalar_one())


def test_tenant_a_cannot_read_tenant_b_memberships(
    clean_db: None, owner_engine, runtime_engine
) -> None:  # type: ignore[no-untyped-def]
    tenant_a = seed_tenant(owner_engine, "tenant-a")
    tenant_b = seed_tenant(owner_engine, "tenant-b")
    seed_user(owner_engine, email="a1@example.com", password="pw-long-enough-1", tenant_id=tenant_a)
    seed_user(owner_engine, email="b1@example.com", password="pw-long-enough-2", tenant_id=tenant_b)
    seed_user(owner_engine, email="b2@example.com", password="pw-long-enough-3", tenant_id=tenant_b)

    assert _count_memberships(runtime_engine, tenant_a) == 1
    assert _count_memberships(runtime_engine, tenant_b) == 2


def test_no_tenant_context_returns_no_tenant_rows(
    clean_db: None, owner_engine, runtime_engine
) -> None:  # type: ignore[no-untyped-def]
    tenant = seed_tenant(owner_engine, "only-tenant")
    seed_user(owner_engine, email="x@example.com", password="pw-long-enough-4", tenant_id=tenant)
    assert _count_memberships(runtime_engine, None) == 0


def test_tenant_a_context_cannot_insert_a_row_for_tenant_b(
    clean_db: None, owner_engine, runtime_engine
) -> None:  # type: ignore[no-untyped-def]
    tenant_a = seed_tenant(owner_engine, "tenant-a")
    tenant_b = seed_tenant(owner_engine, "tenant-b")
    user_id = seed_user(
        owner_engine, email="u@example.com", password="pw-long-enough-5", tenant_id=None
    )

    session = sessionmaker(bind=runtime_engine)()
    try:
        session.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant_a)})
        with pytest.raises((DBAPIError, ProgrammingError)):
            session.execute(
                text(
                    "INSERT INTO tenant_memberships (id, tenant_id, user_id, role) "
                    "VALUES (:id, :tenant, :user, 'VIEWER')"
                ),
                {"id": uuid.uuid4(), "tenant": tenant_b, "user": user_id},
            )
        session.rollback()
    finally:
        session.close()


def test_runtime_role_cannot_bypass_rls(runtime_engine) -> None:  # type: ignore[no-untyped-def]
    with runtime_engine.connect() as conn:
        row = conn.execute(
            text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        ).one()
    assert row.rolsuper is False
    assert row.rolbypassrls is False


def test_runtime_role_cannot_truncate(runtime_engine) -> None:  # type: ignore[no-untyped-def]
    with runtime_engine.connect() as conn, pytest.raises((DBAPIError, ProgrammingError)):
        conn.execute(text("TRUNCATE tenant_memberships"))
