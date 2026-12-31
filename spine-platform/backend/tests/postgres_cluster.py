"""Disposable loopback-only PostgreSQL for synthetic tests; never existing data."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy.engine import URL

TARGET = Path(__file__).resolve().parents[2]


def pg_binary(name):
    suffix = ".exe" if os.name == "nt" else ""
    configured = os.environ.get("SPINE_TEST_PG_BIN")
    choices = [Path(configured)] if configured else []
    choices += [
        Path("C:/Program Files/PostgreSQL/19/bin"),
        Path("/usr/lib/postgresql/19/bin"),
        Path("/usr/lib/postgresql/17/bin"),
    ]
    found = shutil.which(name)
    if found:
        choices.append(Path(found).parent)
    for folder in choices:
        candidate = folder / (name + suffix)
        if candidate.is_file():
            return str(candidate)
    raise RuntimeError(
        "Real PostgreSQL tests require initdb/pg_ctl; set SPINE_TEST_PG_BIN. "
        "No SQLite fallback or silent skip."
    )


def command(args):
    # PIPE handles can be inherited by PostgreSQL's long-lived Windows children,
    # preventing communicate() from reaching EOF after pg_ctl itself exits.
    with tempfile.TemporaryFile() as output:
        result = subprocess.run(
            args,
            stdout=output,
            stderr=subprocess.STDOUT,
            timeout=45,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        output.seek(0)
        message = output.read().decode("utf-8", errors="replace")
    if result.returncode:
        raise RuntimeError(f"Disposable PostgreSQL command failed: {message}")
    return result


@contextmanager
def disposable_cluster():
    root = TARGET / ".local" / "pg-tests"
    root.mkdir(parents=True, exist_ok=True)
    workspace = Path(tempfile.mkdtemp(prefix="phase-c-", dir=root)).resolve()
    sentinel = workspace / ".spine-disposable-cluster"
    sentinel.touch()
    data = workspace / "data"
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    started = False
    try:
        command(
            [
                pg_binary("initdb"),
                "-D",
                str(data),
                "-U",
                "spine_test_admin",
                "--auth=trust",
                "--encoding=UTF8",
                "--no-locale",
            ]
        )
        # Trust is restricted to this short-lived loopback cluster containing
        # synthetic fixtures. No credentials, production data, or exposed ports.
        command(
            [
                pg_binary("pg_ctl"),
                "-D",
                str(data),
                "-l",
                str(workspace / "postgres.log"),
                "-o",
                f"-h 127.0.0.1 -p {port} -c max_connections=20 -c shared_buffers=16MB -c fsync=off",
                "-w",
                "-t",
                "20",
                "start",
            ]
        )
        started = True
        yield URL.create(
            "postgresql+psycopg",
            username="spine_test_admin",
            host="127.0.0.1",
            port=port,
            database="postgres",
        )
    except subprocess.CalledProcessError as error:
        raise RuntimeError(f"Disposable PostgreSQL command failed: {error.stderr}") from error
    finally:
        if started or (data / "postmaster.pid").is_file():
            command([pg_binary("pg_ctl"), "-D", str(data), "-m", "fast", "-w", "-t", "20", "stop"])
        if workspace.is_relative_to(root.resolve()) and sentinel.is_file():
            shutil.rmtree(workspace)
