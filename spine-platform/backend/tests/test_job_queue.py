"""Phase E durable PostgreSQL job queue: real database, forced RLS and guarded claims."""

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError
from test_tenancy import A, B, runtime, seed

from spine_platform.db.session import TenantContext, TenantSession
from spine_platform.jobs import queue
from spine_platform.worker import process_once

OWNER_TIMESTAMP_RESET = "UPDATE job_queue SET run_after = now() - interval '1 second'"


def enqueue_as_api(engine, tenant, key, *, max_attempts=5, url="https://example.com/a"):
    api = runtime(engine, "test_api")
    try:
        with TenantSession(api, scope=TenantContext(tenant)) as session, session.begin():
            return queue.enqueue(
                session,
                kind="CRAWL_SOURCE",
                payload={"url": url},
                idempotency_key=key,
                max_attempts=max_attempts,
            )
    finally:
        api.dispose()


def worker_engine(engine):
    return runtime(engine, "test_worker")


def expire_lease(engine, job_id):
    with engine.begin() as connection:
        connection.execute(
            sa.text(
                "UPDATE job_queue SET lease_expires_at = now() - interval '1 second' WHERE id = :id"
            ),
            {"id": job_id},
        )


def make_all_due(engine):
    with engine.begin() as connection:
        connection.exec_driver_sql(OWNER_TIMESTAMP_RESET)


def row_for(engine, job_id):
    with engine.connect() as connection:
        return (
            connection.execute(sa.text("SELECT * FROM job_queue WHERE id = :id"), {"id": job_id})
            .mappings()
            .one()
        )


@pytest.fixture
def seeded(database):
    seed(database)
    return database


def test_enqueue_is_idempotent_per_tenant(seeded):
    first = enqueue_as_api(seeded, A, "source-1")
    second = enqueue_as_api(seeded, A, "source-1")
    other_tenant = enqueue_as_api(seeded, B, "source-1")
    assert first == second
    assert other_tenant != first
    with seeded.connect() as connection:
        count = connection.exec_driver_sql("SELECT count(*) FROM job_queue").scalar_one()
    assert count == 2


def test_api_role_cannot_claim_or_update_jobs(seeded):
    enqueue_as_api(seeded, A, "source-2")
    api = runtime(seeded, "test_api")
    try:
        with pytest.raises(DBAPIError), api.begin() as connection:
            connection.execute(sa.text("SELECT * FROM claim_next_job('api', 60)"))
        with pytest.raises(DBAPIError), api.begin() as connection:
            connection.exec_driver_sql("UPDATE job_queue SET status = 'SUCCEEDED'")
    finally:
        api.dispose()


def test_worker_cannot_insert_jobs(seeded):
    worker = worker_engine(seeded)
    try:
        with (
            pytest.raises(DBAPIError),
            TenantSession(worker, scope=TenantContext(A)) as session,
            session.begin(),
        ):
            queue.enqueue(session, kind="CRAWL_SOURCE", payload={}, idempotency_key="w")
    finally:
        worker.dispose()


def test_worker_reads_only_the_scoped_tenant_directly(seeded):
    job_b = enqueue_as_api(seeded, B, "b-only")
    worker = worker_engine(seeded)
    try:
        assert queue.read_job(worker, A, job_b) is None
        assert queue.read_job(worker, B, job_b)["status"] == "QUEUED"
    finally:
        worker.dispose()


def test_claim_is_exclusive_and_crosses_tenants_by_design(seeded):
    job_a = enqueue_as_api(seeded, A, "claim-a")
    job_b = enqueue_as_api(seeded, B, "claim-b")
    first_worker = worker_engine(seeded)
    second_worker = worker_engine(seeded)
    try:
        first = queue.claim_next(first_worker, owner="w1")
        second = queue.claim_next(second_worker, owner="w2")
        third = queue.claim_next(second_worker, owner="w2")
        assert {first.id, second.id} == {job_a, job_b}
        assert third is None
        assert first.lease_owner != second.lease_owner
        assert first.attempts == 1
    finally:
        first_worker.dispose()
        second_worker.dispose()


def test_failed_attempt_is_retried_after_backoff_then_terminal(seeded):
    job = enqueue_as_api(seeded, A, "retry", max_attempts=2)
    worker = worker_engine(seeded)
    try:
        claimed = queue.claim_next(worker, owner="w1")
        assert queue.fail(worker, claimed, exc=TimeoutError("slow")) == "QUEUED"
        assert queue.claim_next(worker, owner="w1") is None  # still backing off
        row = row_for(seeded, job)
        assert row["status"] == "QUEUED"
        assert row["last_error"] == "TimeoutError"
        make_all_due(seeded)
        second = queue.claim_next(worker, owner="w1")
        assert second.attempts == 2
        assert queue.fail(worker, second, exc=RuntimeError("x")) == "FAILED"
        assert row_for(seeded, job)["status"] == "FAILED"
        make_all_due(seeded)
        assert queue.claim_next(worker, owner="w1") is None
    finally:
        worker.dispose()


def test_stale_lease_is_recovered_and_the_old_worker_is_fenced(seeded):
    job = enqueue_as_api(seeded, A, "stale")
    worker = worker_engine(seeded)
    try:
        old = queue.claim_next(worker, owner="old")
        expire_lease(seeded, job)
        new = queue.claim_next(worker, owner="new")
        assert new.id == job and new.attempts == 2 and new.lease_owner == "new"
        assert queue.complete(worker, old, result={"stale": True}) is False
        assert queue.complete(worker, new, result={"ok": True}) is True
        row = row_for(seeded, job)
        assert row["status"] == "SUCCEEDED"
        assert row["result"] == {"ok": True}
    finally:
        worker.dispose()


def test_stale_lease_after_final_attempt_is_terminal_not_reclaimed(seeded):
    job = enqueue_as_api(seeded, A, "exhausted", max_attempts=1)
    worker = worker_engine(seeded)
    try:
        queue.claim_next(worker, owner="old")
        expire_lease(seeded, job)
        assert queue.claim_next(worker, owner="new") is None
        row = row_for(seeded, job)
        assert row["status"] == "FAILED"
        assert row["last_error"] == "lease expired after final attempt"
    finally:
        worker.dispose()


def test_invalid_claim_parameters_are_rejected(seeded):
    worker = worker_engine(seeded)
    try:
        with pytest.raises(DBAPIError):
            queue.claim_next(worker, owner="w", lease_seconds=5)
        with pytest.raises(DBAPIError):
            queue.claim_next(worker, owner="", lease_seconds=60)
    finally:
        worker.dispose()


def test_worker_process_once_completes_and_records_result(seeded):
    job = enqueue_as_api(seeded, A, "process-ok")
    worker = worker_engine(seeded)
    try:
        status = process_once(
            worker,
            owner="w",
            handlers={"CRAWL_SOURCE": lambda payload: {"echo": payload["url"]}},
        )
        assert status == "SUCCEEDED"
        assert row_for(seeded, job)["result"] == {"echo": "https://example.com/a"}
        assert process_once(worker, owner="w", handlers={}) is None
    finally:
        worker.dispose()


def test_handler_error_records_only_the_exception_class(seeded):
    job = enqueue_as_api(seeded, A, "process-fail", max_attempts=1)
    worker = worker_engine(seeded)

    def leaky(payload):
        raise RuntimeError("secret https://internal.example/token=abc")

    try:
        assert process_once(worker, owner="w", handlers={"CRAWL_SOURCE": leaky}) == "FAILED"
        row = row_for(seeded, job)
        assert row["last_error"] == "RuntimeError"
        assert "token" not in row["last_error"]
    finally:
        worker.dispose()


def test_payload_and_result_size_limits_are_enforced(seeded):
    api = runtime(seeded, "test_api")
    try:
        with (
            pytest.raises(DBAPIError),
            TenantSession(api, scope=TenantContext(A)) as session,
            session.begin(),
        ):
            queue.enqueue(
                session,
                kind="CRAWL_SOURCE",
                payload={"url": "https://example.com/" + "a" * 9000},
                idempotency_key="too-big",
            )
    finally:
        api.dispose()


def test_backoff_schedule_is_bounded():
    assert [queue.backoff_seconds(n) for n in range(1, 8)] == [30, 60, 120, 240, 480, 900, 900]
    with pytest.raises(ValueError):
        queue.backoff_seconds(0)


def test_error_sanitizer_keeps_only_the_class_name():
    assert queue.sanitize_error(ValueError("https://secret.example")) == "ValueError"


def test_unknown_job_kind_is_refused_before_any_write():
    with pytest.raises(ValueError):
        queue.enqueue(object(), kind="DELETE_EVERYTHING", payload={}, idempotency_key="x")
