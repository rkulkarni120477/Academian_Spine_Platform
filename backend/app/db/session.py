"""Engine and session factory with transaction-scoped tenant context.

The tenant is passed to PostgreSQL with ``set_config(..., is_local => true)``.
That setting lasts only for the current transaction, so a pooled connection
cannot carry one tenant's context into another request.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

TENANT_SETTING = "app.tenant_id"


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    return create_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
    )


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False, autoflush=False)


def dispose_engine() -> None:
    """Close pooled connections and forget the cached engine (used by tests)."""
    get_engine().dispose()
    get_engine.cache_clear()
    get_session_factory.cache_clear()


def set_tenant_context(session: Session, tenant_id: uuid.UUID | None) -> None:
    """Bind row-level security to one tenant for the rest of this transaction.

    Passing ``None`` clears the setting; RLS then returns no tenant rows.
    """
    value = str(tenant_id) if tenant_id is not None else ""
    session.execute(
        text("SELECT set_config(:name, :value, true)"), {"name": TENANT_SETTING, "value": value}
    )


def db_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request, closed afterwards."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()
