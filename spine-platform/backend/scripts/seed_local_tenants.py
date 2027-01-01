"""Add the 'Academian' tenant and a second membership for the local CREATOR test account.

Local development only. Refuses to run unless SPINE_ENV=local in backend/.env.
Idempotent: safe to re-run. Does not touch legacy tables, and does not change passwords.
Passwords stay in the gitignored .localdb/seed-passwords.txt and are never printed.
"""

import sys
import uuid
from pathlib import Path

import sqlalchemy as sa

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import local_db  # noqa: E402
from seed_local_users import read_env_file  # noqa: E402

BACKEND = HERE.parent
ENV_FILE = BACKEND / ".env"
# The bootstrap tenant already uses the slug "academian" (named "Academian Local"),
# so the new tenant named "Academian" gets its own slug.
SECOND_TENANT_SLUG = "academian-2"
SECOND_TENANT_NAME = "Academian"
SECOND_TENANT_MEMBER = ("creator@local.invalid", "CREATOR")


def main() -> int:
    env = read_env_file(ENV_FILE)
    if env.get("SPINE_ENV") != "local":
        print("Refusing to seed: SPINE_ENV must be 'local' in backend/.env")
        return 1

    superuser_secret = local_db.load_secrets()["superuser"]
    if isinstance(superuser_secret, dict):
        superuser_secret = superuser_secret["password"]
    engine = sa.create_engine(local_db.url(local_db.SUPERUSER, superuser_secret), future=True)
    email, role = SECOND_TENANT_MEMBER
    try:
        with engine.begin() as conn:
            tenant_id = conn.scalar(
                sa.text(
                    "INSERT INTO tenants (id, slug, name) VALUES (:id, :slug, :name) "
                    "ON CONFLICT (slug) DO UPDATE SET is_active = true "
                    "RETURNING id"
                ),
                {"id": uuid.uuid4(), "slug": SECOND_TENANT_SLUG, "name": SECOND_TENANT_NAME},
            )
            user_id = conn.scalar(
                sa.text("SELECT id FROM users WHERE email = :email"), {"email": email}
            )
            if user_id is None:
                print(f"Account {email} does not exist. Run seed_local_users.py first.")
                return 1
            conn.execute(
                sa.text(
                    "INSERT INTO tenant_memberships (tenant_id, user_id, role, is_active) "
                    "VALUES (:tenant, :user, :role, true) "
                    "ON CONFLICT (tenant_id, user_id) "
                    "DO UPDATE SET role = EXCLUDED.role, is_active = true"
                ),
                {"tenant": tenant_id, "user": user_id, "role": role},
            )
    finally:
        engine.dispose()

    print(f"Tenant '{SECOND_TENANT_SLUG}' is active; {email} ({role}) is a member.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
