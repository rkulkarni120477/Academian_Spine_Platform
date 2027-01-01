"""Grant the platform super administrator and keep tenant roles in step with memberships.

Local development only. Refuses to run unless SPINE_ENV=local in backend/.env.
Idempotent. Run after seed_local_users.py and seed_local_tenants.py.
"""

import sys
from pathlib import Path

import sqlalchemy as sa

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import local_db  # noqa: E402
from seed_local_users import read_env_file  # noqa: E402

BACKEND = HERE.parent
ENV_FILE = BACKEND / ".env"
SUPER_ADMIN_EMAIL = "rkulkarni@academian.com"


def main() -> int:
    env = read_env_file(ENV_FILE)
    if env.get("SPINE_ENV") != "local":
        print("Refusing to seed: SPINE_ENV must be 'local' in backend/.env")
        return 1
    superuser_secret = local_db.load_secrets()["superuser"]
    if isinstance(superuser_secret, dict):
        superuser_secret = superuser_secret["password"]
    engine = sa.create_engine(local_db.url(local_db.SUPERUSER, superuser_secret), future=True)
    try:
        with engine.begin() as conn:
            granted = conn.execute(
                sa.text(
                    "INSERT INTO platform_roles (user_id, role) "
                    "SELECT id, 'SUPER_ADMIN' FROM users WHERE lower(email) = lower(:email) "
                    "ON CONFLICT (user_id) DO NOTHING"
                ),
                {"email": SUPER_ADMIN_EMAIL},
            ).rowcount
            synced = conn.execute(
                sa.text(
                    "INSERT INTO tenant_user_roles (tenant_id, user_id, role) "
                    "SELECT tenant_id, user_id, role FROM tenant_memberships "
                    "ON CONFLICT DO NOTHING"
                )
            ).rowcount
    finally:
        engine.dispose()
    print(f"Super administrator grant added: {granted}. Membership roles added: {synced}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
