"""Generation worker: polls one tenant's queued jobs and runs them.

Run as a separate process from the API:

    python -m app.workers.generation_worker --tenant-slug <slug> [--once]

The worker is tenant-scoped by argument. It never scans across tenants, so row-level security
still applies to every query it makes. Provider selection uses the ``generation`` purpose,
which is Bedrock only.
"""

from __future__ import annotations

import argparse
import logging
import time
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Tenant
from app.db.session import get_session_factory, set_tenant_context
from app.services.generation.models import GenerationJob, JobStatus
from app.services.generation.runner import run_job
from app.services.llm.provider import ChatProvider, build_provider

logger = logging.getLogger("generation_worker")


def _tenant_id(db: Session, slug: str) -> uuid.UUID | None:
    return db.scalar(select(Tenant.id).where(Tenant.slug == slug, Tenant.is_active.is_(True)))


def process_next(db: Session, tenant_id: uuid.UUID, provider: ChatProvider) -> uuid.UUID | None:
    """Claim and run the oldest queued job for a tenant. Returns the job id, or None."""
    set_tenant_context(db, tenant_id)
    job_id = db.scalar(
        select(GenerationJob.id)
        .where(GenerationJob.status == JobStatus.QUEUED)
        .order_by(GenerationJob.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job_id is None:
        db.rollback()
        return None
    run_job(db, job_id, provider)
    return job_id


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run queued generation jobs for one tenant.")
    parser.add_argument("--tenant-slug", required=True)
    parser.add_argument("--once", action="store_true", help="process the queue once and exit")
    parser.add_argument("--poll-seconds", type=float, default=5.0)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = get_settings()
    provider = build_provider(settings, "generation")

    with get_session_factory()() as session:
        tenant_id = _tenant_id(session, args.tenant_slug.strip().lower())
    if tenant_id is None:
        logger.error("tenant not found or inactive")
        return 2

    while True:
        with get_session_factory()() as session:
            done = process_next(session, tenant_id, provider)
        if done is not None:
            logger.info("processed job %s", done)
            continue
        if args.once:
            return 0
        time.sleep(args.poll_seconds)


if __name__ == "__main__":
    raise SystemExit(main())
