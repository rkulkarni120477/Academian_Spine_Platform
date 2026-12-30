"""Create or update the bootstrap admin account from backend/.env (local/dev only).

Usage (from backend/):

    .\\.venv\\Scripts\\python.exe -m scripts.seed_admin

Reads BOOTSTRAP_ADMIN_EMAIL, BOOTSTRAP_ADMIN_PASSWORD, BOOTSTRAP_ADMIN_TENANT_SLUG and
BOOTSTRAP_ADMIN_USERNAME. The password is hashed with bcrypt and never printed.

The runtime role (DATABASE_URL) can insert users and memberships but cannot create
tenants. If the tenant does not exist, the script creates it through
MIGRATION_DATABASE_URL, which must be set for that single command.
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.models import MembershipRole, Tenant, TenantMembership, User
from app.db.session import get_engine, set_tenant_context

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
TENANT_NAME = "Academian"


def _read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _required(env: dict[str, str], name: str) -> str:
    value = os.environ.get(name, env.get(name, "")).strip()
    if not value:
        raise SystemExit(f"{name} is missing in backend/.env. Nothing was changed.")
    return value


def main() -> None:
    env = _read_env_file(ENV_FILE)
    email = _required(env, "BOOTSTRAP_ADMIN_EMAIL").lower()
    password = _required(env, "BOOTSTRAP_ADMIN_PASSWORD")
    tenant_slug = _required(env, "BOOTSTRAP_ADMIN_TENANT_SLUG")
    name = _required(env, "BOOTSTRAP_ADMIN_USERNAME")

    settings = get_settings()
    password_hash = hash_password(password, rounds=settings.bcrypt_rounds)

    app_engine = get_engine()
    AppSession = sessionmaker(bind=app_engine, expire_on_commit=False, autoflush=False)

    with AppSession() as session:
        tenant = session.scalar(select(Tenant).where(Tenant.slug == tenant_slug))
        tenant_id = tenant.id if tenant else None

    if tenant_id is None:
        owner_url = os.environ.get("MIGRATION_DATABASE_URL", env.get("MIGRATION_DATABASE_URL", ""))
        if not owner_url.strip():
            raise SystemExit(
                f"Tenant '{tenant_slug}' does not exist and the runtime role cannot create it. "
                "Set MIGRATION_DATABASE_URL for this one command, then run again."
            )
        owner_engine = create_engine(owner_url.strip(), pool_pre_ping=True)
        OwnerSession = sessionmaker(bind=owner_engine, expire_on_commit=False)
        tenant_id = uuid.uuid4()
        with OwnerSession() as owner:
            owner.add(Tenant(id=tenant_id, slug=tenant_slug, name=TENANT_NAME, is_active=True))
            owner.commit()
        owner_engine.dispose()
        print(f"Created tenant '{tenant_slug}'.")

    with AppSession() as session:
        set_tenant_context(session, tenant_id)
        user = session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(id=uuid.uuid4(), email=email, name=name, is_active=True)
            session.add(user)
            session.flush()
            print(f"Created user {email}.")
        else:
            user.name = name
            user.is_active = True
            print(f"Updated user {email}.")
        user.password_hash = password_hash

        membership = session.scalar(
            select(TenantMembership).where(
                TenantMembership.tenant_id == tenant_id,
                TenantMembership.user_id == user.id,
            )
        )
        if membership is None:
            session.add(
                TenantMembership(
                    id=uuid.uuid4(),
                    tenant_id=tenant_id,
                    user_id=user.id,
                    role=MembershipRole.ADMIN,
                    is_active=True,
                )
            )
            print(f"Granted ADMIN membership in '{tenant_slug}'.")
        else:
            membership.role = MembershipRole.ADMIN
            membership.is_active = True
            print(f"Ensured ADMIN membership in '{tenant_slug}'.")
        session.commit()
    print("Done. The password was stored as a bcrypt hash and not printed.")


if __name__ == "__main__":
    main()
