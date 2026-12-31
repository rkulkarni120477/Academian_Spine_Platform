"""Create or update local-mode test accounts in the local PostgreSQL database.

Local development only. Refuses to run unless SPINE_ENV=local in backend/.env.

- One admin for the bootstrap tenant (BOOTSTRAP_ADMIN_TENANT_SLUG, BOOTSTRAP_ADMIN_EMAIL).
- Test users for CREATOR, SME_REVIEWER and VIEWER in the same tenant.
- Passwords look like "academian" plus three digits. They are kept in the gitignored file
  .localdb/seed-passwords.txt. Only scrypt hashes are written to the database.
- Idempotent: existing passwords in the file are reused; missing ones are generated.
"""

import secrets
import sys
import uuid
from pathlib import Path

import sqlalchemy as sa

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import local_db  # noqa: E402

from spine_platform.auth.local import hash_password  # noqa: E402

BACKEND = HERE.parent
ENV_FILE = BACKEND / ".env"
PASSWORD_FILE = local_db.LOCAL / "seed-passwords.txt"
TENANT_NAME = "Academian Local"
TEST_DOMAIN = "local.invalid"


def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"')
    return values


def accounts(env: dict[str, str]) -> list[tuple[str, str, str]]:
    admin_email = env["BOOTSTRAP_ADMIN_EMAIL"]
    return [
        (admin_email, "Local Admin", "ADMIN"),
        ("rkulkarni@academian.com", "R Kulkarni", "ADMIN"),
        (f"creator@{TEST_DOMAIN}", "Local Creator", "CREATOR"),
        (f"sme@{TEST_DOMAIN}", "Local SME Reviewer", "SME_REVIEWER"),
        (f"viewer@{TEST_DOMAIN}", "Local Viewer", "VIEWER"),
    ]


def load_passwords() -> dict[str, str]:
    if not PASSWORD_FILE.exists():
        return {}
    found = {}
    for line in PASSWORD_FILE.read_text(encoding="utf-8").splitlines():
        if "\t" in line:
            email, password = line.split("\t", 1)
            found[email] = password
    return found


def new_password() -> str:
    return "academian" + "".join(secrets.choice("0123456789") for _ in range(3))


def main() -> int:
    env = read_env_file(ENV_FILE)
    if env.get("SPINE_ENV") != "local":
        print("Refusing to seed: SPINE_ENV must be 'local' in backend/.env")
        return 1

    superuser_secret = local_db.load_secrets()["superuser"]
    if isinstance(superuser_secret, dict):
        superuser_secret = superuser_secret["password"]
    engine = sa.create_engine(local_db.url(local_db.SUPERUSER, superuser_secret), future=True)

    tenant_slug = env["BOOTSTRAP_ADMIN_TENANT_SLUG"]
    passwords = load_passwords()
    created_passwords = False
    summary = []
    try:
        with engine.begin() as conn:
            tenant_id = conn.scalar(
                sa.text(
                    "INSERT INTO tenants (id, slug, name) VALUES (:id, :slug, :name) "
                    "ON CONFLICT (slug) DO UPDATE SET is_active = true RETURNING id"
                ),
                {"id": uuid.uuid4(), "slug": tenant_slug, "name": TENANT_NAME},
            )
            for email, name, role in accounts(env):
                user_id = conn.scalar(
                    sa.text("SELECT id FROM users WHERE email = :email"), {"email": email}
                )
                if user_id is None:
                    user_id = uuid.uuid4()
                    conn.execute(
                        sa.text(
                            "INSERT INTO users (id, email, name, role, cognito_sub, is_active) "
                            "VALUES (:id, :email, :name, CAST(:role AS user_role), :sub, true)"
                        ),
                        {
                            "id": user_id,
                            "email": email,
                            "name": name,
                            "role": role,
                            "sub": str(user_id),
                        },
                    )
                else:
                    conn.execute(
                        sa.text(
                            "UPDATE users SET is_active = true, "
                            "role = CAST(:role AS user_role), name = :name WHERE id = :id"
                        ),
                        {"id": user_id, "role": role, "name": name},
                    )
                conn.execute(
                    sa.text(
                        "INSERT INTO tenant_memberships (tenant_id, user_id, role, is_active) "
                        "VALUES (:tenant, :user, :role, true) "
                        "ON CONFLICT (tenant_id, user_id) "
                        "DO UPDATE SET role = EXCLUDED.role, is_active = true"
                    ),
                    {"tenant": tenant_id, "user": user_id, "role": role},
                )
                if email not in passwords:
                    passwords[email] = new_password()
                    created_passwords = True
                conn.execute(
                    sa.text(
                        "INSERT INTO local_credentials (user_id, password_hash) "
                        "VALUES (:user, :hash) "
                        "ON CONFLICT (user_id) DO UPDATE SET "
                        "password_hash = EXCLUDED.password_hash, updated_at = now()"
                    ),
                    {"user": user_id, "hash": hash_password(passwords[email])},
                )
                summary.append((email, role))
    finally:
        engine.dispose()

    if created_passwords or not PASSWORD_FILE.exists():
        PASSWORD_FILE.parent.mkdir(parents=True, exist_ok=True)
        PASSWORD_FILE.write_text(
            "".join(f"{email}\t{passwords[email]}\n" for email, _, _ in accounts(env)),
            encoding="utf-8",
        )

    print(f"Seeded tenant '{tenant_slug}' with {len(summary)} local accounts:")
    for email, role in summary:
        print(f"  {role:13} {email}")
    print(f"Passwords are in {PASSWORD_FILE} (gitignored); values are not printed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
