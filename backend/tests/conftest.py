"""Test configuration.

Integration tests need two connection strings, supplied through the environment and
never written to files:

- ACADEMIAN_TEST_DATABASE_URL: runtime role (spine_app). RLS applies.
- ACADEMIAN_TEST_OWNER_URL: schema owner. Used only to seed and truncate fixtures.

Without them, integration tests are skipped and unit tests still run.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from dataclasses import dataclass

import pytest

RUNTIME_URL = os.environ.get("ACADEMIAN_TEST_DATABASE_URL", "")
OWNER_URL = os.environ.get("ACADEMIAN_TEST_OWNER_URL", "")
HAS_DB = bool(RUNTIME_URL and OWNER_URL)

# Configure the app before anything imports it. Settings are cached on first use.
os.environ["APP_ENV"] = "test"
os.environ["AUTH_SECRET"] = "test-secret-" + "x" * 40
os.environ["BCRYPT_ROUNDS"] = "10"
os.environ["CORS_ORIGINS"] = "http://localhost:3000"
if RUNTIME_URL:
    os.environ["DATABASE_URL"] = RUNTIME_URL

requires_db = pytest.mark.skipif(
    not HAS_DB, reason="set ACADEMIAN_TEST_DATABASE_URL and ACADEMIAN_TEST_OWNER_URL"
)

PASSWORD = "correct-horse-battery"


@dataclass(frozen=True)
class SeededTenant:
    id: uuid.UUID
    slug: str


@pytest.fixture
def owner_engine() -> Iterator[object]:
    from sqlalchemy import create_engine

    engine = create_engine(OWNER_URL)
    yield engine
    engine.dispose()


@pytest.fixture
def clean_db(owner_engine: object) -> Iterator[None]:
    """Empty all platform tables before each integration test."""
    from sqlalchemy import text

    with owner_engine.begin() as conn:  # type: ignore[attr-defined]
        conn.execute(
            text(
                "TRUNCATE audit_events, spine_source_bindings, library_sources, spine_rows, spine_versions, spines, auth_sessions, "
                "tenant_memberships, users, tenants RESTART IDENTITY CASCADE"
            )
        )
    yield


@pytest.fixture
def reset_limiter() -> Iterator[None]:
    from app.api.routes import auth

    auth._limiter.cache_clear()
    yield
    auth._limiter.cache_clear()
