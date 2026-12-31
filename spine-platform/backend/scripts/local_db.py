"""Local development PostgreSQL: initialise, start, migrate and report status.

Everything lives under ``backend/.localdb/`` (gitignored): the data directory, the port, and the
generated role passwords. The cluster listens on 127.0.0.1 only. Never use this for real data.

Usage (from backend/)::

    .\\.venv\\Scripts\\python.exe scripts\\local_db.py init  # cluster, roles, DB, migrate
    .\\.venv\\Scripts\\python.exe scripts\\local_db.py start
    .\\.venv\\Scripts\\python.exe scripts\\local_db.py stop
    .\\.venv\\Scripts\\python.exe scripts\\local_db.py status
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
LOCAL = BACKEND / ".localdb"
DATA = LOCAL / "pgdata"
SECRETS = LOCAL / "secrets.json"
PORT = int(os.environ.get("SPINE_LOCAL_DB_PORT", "5433"))
PG_BIN = Path(os.environ.get("SPINE_PG_BIN", "C:/Program Files/PostgreSQL/19/bin"))
DB_NAME = "spine_local"
SUPERUSER = "spine_local_super"
ROLES = {
    "spine_local_owner": "spine_schema_owner",
    "spine_local_api": "spine_api",
    "spine_local_worker": "spine_worker",
    "spine_local_human": "spine_human_approver",
}


def tool(name: str) -> str:
    return str(PG_BIN / f"{name}.exe")


def load_secrets() -> dict:
    return json.loads(SECRETS.read_text(encoding="utf-8")) if SECRETS.exists() else {}


def save_secrets(data: dict) -> None:
    LOCAL.mkdir(exist_ok=True)
    SECRETS.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _literal(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ValueError("unexpected characters in a generated password")
    return value


def url(user: str, password: str, database: str = DB_NAME) -> str:
    return f"postgresql+psycopg://{user}:{password}@127.0.0.1:{PORT}/{database}"


def run(args: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(args, check=True, capture_output=True, text=True, **kwargs)


def is_running() -> bool:
    if not DATA.exists():
        return False
    result = subprocess.run(
        [tool("pg_ctl"), "-D", str(DATA), "status"], capture_output=True, text=True
    )
    return result.returncode == 0


def start() -> None:
    if is_running():
        print("already running")
        return
    run(
        [
            tool("pg_ctl"),
            "-D",
            str(DATA),
            "-l",
            str(LOCAL / "postgres.log"),
            "-o",
            f"-p {PORT} -c listen_addresses=127.0.0.1",
            "-w",
            "start",
        ]
    )
    print(f"started on 127.0.0.1:{PORT}")


def stop() -> None:
    if is_running():
        run([tool("pg_ctl"), "-D", str(DATA), "-m", "fast", "stop", "-w"])
        print("stopped")
    else:
        print("not running")


def init() -> None:
    from sqlalchemy import create_engine, text

    LOCAL.mkdir(exist_ok=True)
    secrets_data = load_secrets()
    if not DATA.exists():
        superpass = secrets.token_urlsafe(24)
        pwfile = LOCAL / "superuser.pw"
        pwfile.write_text(superpass, encoding="utf-8")
        run(
            [
                tool("initdb"),
                "-D",
                str(DATA),
                "-U",
                SUPERUSER,
                "--pwfile",
                str(pwfile),
                "-E",
                "UTF8",
                "--auth-host=scram-sha-256",
                "--auth-local=scram-sha-256",
            ]
        )
        pwfile.unlink()
        secrets_data["superuser"] = superpass
        save_secrets(secrets_data)
        print("initialised data directory")
    start()
    superpass = secrets_data["superuser"]
    admin = create_engine(url(SUPERUSER, superpass, "postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        exists = connection.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": DB_NAME}
        ).scalar()
        if not exists:
            connection.exec_driver_sql(f'CREATE DATABASE "{DB_NAME}" OWNER spine_schema_owner')
        connection.exec_driver_sql(
            (Path(__file__).resolve().parents[1] / "src/spine_platform/db/roles.sql").read_text(
                encoding="utf-8"
            ),
            execution_options={"no_parameters": True},
        )
    admin.dispose()

    role_passwords = secrets_data.setdefault("roles", {})
    admin = create_engine(url(SUPERUSER, superpass, DB_NAME), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        for login, group in ROLES.items():
            if login not in role_passwords:
                role_passwords[login] = secrets.token_urlsafe(24)
            exists = connection.execute(
                text("SELECT 1 FROM pg_roles WHERE rolname = :name"), {"name": login}
            ).scalar()
            if not exists:
                # CREATE/ALTER ROLE take no bind parameters. Generated passwords are URL-safe
                # (token_urlsafe), so a quoted literal is safe here.
                connection.exec_driver_sql(
                    f'CREATE ROLE "{login}" LOGIN IN ROLE "{group}" '
                    f"PASSWORD '{_literal(role_passwords[login])}'"
                )
            else:
                connection.exec_driver_sql(
                    f'ALTER ROLE "{login}" WITH LOGIN '
                    f"PASSWORD '{_literal(role_passwords[login])}'"
                )
    admin.dispose()
    save_secrets(secrets_data)

    migrate(url(SUPERUSER, superpass, DB_NAME))
    print("roles and migrations ready")


def migrate(database_url: str) -> None:
    from alembic.config import Config
    from sqlalchemy import create_engine

    from alembic import command

    engine = create_engine(database_url, hide_parameters=True)
    config = Config(str(BACKEND / "alembic.ini"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    engine.dispose()


def status() -> None:
    print("running" if is_running() else "stopped", f"(127.0.0.1:{PORT}, {DB_NAME})")
    print("roles:", ", ".join(ROLES) if load_secrets().get("roles") else "not created")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", choices=["init", "start", "stop", "status", "migrate"])
    args = parser.parse_args()
    if args.command == "init":
        init()
    elif args.command == "start":
        start()
    elif args.command == "stop":
        stop()
    elif args.command == "migrate":
        superpass = load_secrets()["superuser"]
        migrate(url(SUPERUSER, superpass, DB_NAME))
        print("migrated")
    else:
        status()
    return 0


if __name__ == "__main__":
    sys.exit(main())
