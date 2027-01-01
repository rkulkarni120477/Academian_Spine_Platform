# Phase E — slice 1 report

Scope: PostgreSQL job queue, guarded worker claims, worker processing loop, and the
SSRF-safe HTTPS fetch primitive. Route porting, generation in the worker, source lifecycle
and object storage are later slices.

## Changed files
- backend/alembic/versions/0004_job_queue.py
- backend/src/spine_platform/db/jobs.sql (table, forced RLS, grants, claim function)
- backend/src/spine_platform/jobs/queue.py (enqueue, claim, complete, fail, read)
- backend/src/spine_platform/crawl/guard.py (validation and pinned fetch)
- backend/src/spine_platform/worker.py (serve loop, handler table, DB-backed main path)
- backend/tests/test_job_queue.py (real PostgreSQL)
- backend/tests/test_crawl_guard.py (no network)
- docs/DECISIONS-LOG.md (Phase E section appended)

## Results
- Full suite: 193 passed, 0 skipped (150 before this slice). Run took 7 minutes.
- New tests: 43 passed. They include exclusive claims, cross-tenant claim, RLS isolation,
  role denial for API and worker, retry and backoff, stale-lease fencing, and SSRF refusals.
- Ruff lint and format: clean.

## Deviations and questions
See DECISIONS-LOG.md, Phase E section. Not yet verified: live HTTPS/SNI against a real
endpoint, RDS-backed worker configuration, and Docker runtime.

## Slice 2 — national CSV export route

Changed files:
- backend/src/spine_platform/export/national.py (14-column CSV, ported from the reference)
- backend/src/spine_platform/spines/export_service.py (reference read rules, current-version rows)
- backend/src/spine_platform/main.py (route `/api/v1/spines/{spine_id}/export`, capability `spines.read`)
- backend/tests/test_spine_export.py (18 tests: golden, role rules, tenant isolation, eligibility, refusals)
- docs/DECISIONS-LOG.md (slice 2 section)

Results: full suite 211 passed, no skips (193 before). Lint and format clean.
The CSV matches the Phase A goldens byte for byte.

Not ported: XLSX (needs the Self_Check sheet), K-12 and non-legacy profiles, CRE/USMO workbook,
S3 persistence and presigned URLs, and the other reference spine routes (create, list, edit,
generation, review, etc.).

## Closure

**Status: closed.** Phase E is complete, with the items below recorded in DECISIONS-LOG.md.

- **Route ports and services:** spines, library, generation, reviews, approvals, exports (national CSV/XLSX and CRE 233-column), crawl and evidence, USMO, taxonomy, catalogues and alignments, K-12 generation, enrichment, and the disabled crosswalk.
- **Worker:** PostgreSQL queue with leases and retries. Dispatch for generation, K-12, enrichment, and crawl. Bedrock provider from the environment, failing closed when unset.
- **Approved enrichment apply:** through `POST /api/v1/approvals/{id}/apply`, using the human approver role, guarded by migrations 0021 and 0022.
- **Parity:** the 21 parity tests pass against the reference oracle. This includes the national XLSX golden, which is current. The earlier "stale golden" note was caused by missing reference dependencies in this environment, not a stale golden.
- **Full backend suite:** 434 passed, 0 failed.
- **Invariant tests:** `tests/test_invariants.py` covers INV-1 to INV-9. INV-3, INV-6 and INV-8 are covered together with existing tests (`test_enrichment.py`, `test_enrichment_apply.py`, `infra/tests/test_network.py`).

**Deviations and open items carried forward:**
- Revision is not bumped on enrichment apply (DECISIONS-LOG slice 17).
- K-12 ownership: CREATOR must own the spine (user decision).
- MCP is Phase G.
- LangSmith tracing is on hold.
