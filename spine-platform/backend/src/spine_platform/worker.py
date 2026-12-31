"""Worker process: heartbeat plus PostgreSQL job consumption (Phase E).

``run`` keeps the Phase B idle heartbeat. ``serve`` claims due jobs from the PostgreSQL queue,
runs the registered handler and records success, retry or terminal failure. Job payloads and
exception messages are never logged; only job ids, kinds and exception class names are.
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import tempfile
import time
import uuid
from collections.abc import Callable, Mapping
from pathlib import Path
from threading import Event
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy.engine import Engine

from spine_platform.crawl.guard import UnsafeTargetError, fetch_public_https
from spine_platform.enrichment.service import run_enrichment_job
from spine_platform.generation.pipeline import ChatProvider, UnconfiguredProvider
from spine_platform.generation.service import run_generation_job
from spine_platform.jobs import queue
from spine_platform.k12.service import run_k12_job
from spine_platform.llm.bedrock import ProviderError, provider_from_environment
from spine_platform.spines.crawl import CRAWL_JOB_KIND, run_crawl_job

logger = logging.getLogger(__name__)
HEARTBEAT_SECONDS = 5
STALE_SECONDS = 30
IDLE_SECONDS = 2.0

Handler = Callable[[dict[str, Any]], dict[str, Any]]


def crawl_source(payload: dict[str, Any]) -> dict[str, Any]:
    url = payload.get("url")
    if not isinstance(url, str) or not url:
        raise UnsafeTargetError("crawl job has no URL")
    fetched = fetch_public_https(url)
    return {
        "status_code": fetched.status_code,
        "body_bytes": fetched.body_bytes,
        "redirects": fetched.redirects,
        "final_host": urlsplit(fetched.final_url).hostname or "",
    }


HANDLERS: Mapping[str, Handler] = {"CRAWL_SOURCE": crawl_source}


def process_once(
    engine: Engine,
    *,
    owner: str,
    handlers: Mapping[str, Handler] = HANDLERS,
    provider: ChatProvider | None = None,
) -> str | None:
    """Claim and process one job. Returns the resulting status, or None when nothing was due."""
    job = queue.claim_next(engine, owner=owner)
    if job is None:
        return None
    try:
        if job.kind == "GENERATE_SPINE":
            result = run_generation_job(engine, job, provider or UnconfiguredProvider())
        elif job.kind == "ENRICH_SPINE":
            result = run_enrichment_job(engine, job, provider or UnconfiguredProvider())
        elif job.kind == "GENERATE_K12":
            result = run_k12_job(engine, job, provider or UnconfiguredProvider())
        elif job.kind == CRAWL_JOB_KIND and "library_source_id" in job.payload:
            result = run_crawl_job(engine, job)
        else:
            handler = handlers.get(job.kind)
            if handler is None:
                raise UnsafeTargetError("no handler is registered for this job kind")
            result = handler(job.payload)
    except Exception as exc:  # noqa: BLE001 - every failure becomes a queue outcome
        status = queue.fail(engine, job, exc=exc)
        logger.warning(
            "job %s %s after attempt %d: %s", job.id, status, job.attempts, type(exc).__name__
        )
        return status
    if queue.complete(engine, job, result=result):
        logger.info("job %s SUCCEEDED on attempt %d", job.id, job.attempts)
        return "SUCCEEDED"
    logger.warning("job %s lease was lost before completion", job.id)
    return "LEASE_LOST"


def serve(
    stop: Event,
    path: Path,
    engine: Engine,
    *,
    owner: str,
    handlers: Mapping[str, Handler] = HANDLERS,
    idle_seconds: float = IDLE_SECONDS,
    provider: ChatProvider | None = None,
) -> None:
    logger.info("worker %s consuming PostgreSQL jobs", owner)
    try:
        while not stop.is_set():
            path.touch()
            if process_once(engine, owner=owner, handlers=handlers, provider=provider) is None:
                stop.wait(idle_seconds)
    finally:
        path.unlink(missing_ok=True)


def heartbeat_path() -> Path:
    return (
        Path(os.environ.get("SPINE_WORKER_HEARTBEAT", ""))
        if os.environ.get("SPINE_WORKER_HEARTBEAT")
        else Path(tempfile.gettempdir()) / "spine-worker.heartbeat"
    )


def healthy(path: Path, *, now: float | None = None) -> bool:
    try:
        age = (time.time() if now is None else now) - path.stat().st_mtime
        # Windows filesystem timestamps may lead time.time() by a fraction of
        # a second. Large future timestamps still fail closed.
        return -1 <= age <= STALE_SECONDS
    except OSError:
        return False


def run(stop: Event, path: Path, *, interval: float = HEARTBEAT_SECONDS) -> None:
    logger.info("Worker heartbeat only; no database job consumption configured")
    try:
        while not stop.is_set():
            path.touch()
            stop.wait(interval)
    finally:
        path.unlink(missing_ok=True)


def _configured_provider() -> ChatProvider | None:
    """The Bedrock provider when configured.

    None leaves model-backed jobs to fail closed in UnconfiguredProvider.
    """
    try:
        return provider_from_environment()
    except ProviderError:
        logger.warning("model provider is not configured; model-backed jobs will fail closed")
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="check heartbeat without starting worker"
    )
    args = parser.parse_args()
    path = heartbeat_path()
    if args.check:
        return 0 if healthy(path) else 1
    logging.basicConfig(level=logging.INFO)
    stop = Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    secret_arn = os.environ.get("SPINE_WORKER_DB_SECRET_ARN")
    if secret_arn:
        from spine_platform.db.session import engine_from_secret

        engine = engine_from_secret(secret_arn, os.environ["SPINE_DB_CA_FILE"])
        owner = f"worker-{os.getpid()}-{uuid.uuid4().hex[:8]}"
        try:
            serve(stop, path, engine, owner=owner, provider=_configured_provider())
        finally:
            engine.dispose()
    else:
        run(stop, path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
