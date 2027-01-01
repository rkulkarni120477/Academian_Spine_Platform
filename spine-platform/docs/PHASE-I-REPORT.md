# Phase I report: hardening and cutover plan

## Results

| Check | Result |
|---|---|
| Backend full suite (`backend/tests`) | 531 passed, 0 failed, exit 0 |
| Export parity (`parity/`, reference oracle) | 21 passed |
| Invariant tests | Included in the full suite (`test_invariants.py`) |
| Secret scan (pattern scan, 428 tracked and new files) | No matches. `.env`, `.localdb/` and `frontend/out/` are git-ignored |
| Frontend typecheck, lint, format, build, `npm test` | Pass (Phase H slice 1) |

The secret scan is a pattern scan, not a dedicated scanner. Run gitleaks or an equivalent
before production sign-off.

## Files added in Phase I

- `docs/CUTOVER-PLAN.md`: preconditions, migration areas, ordered cutover gates, rollback,
  Lambda retirement gates, operational prerequisites, open questions. Not executed.
- `docs/PHASE-I-REPORT.md`: this report.

## Phase H status

Phase H is closed with one exception: tenant switching is not browser-verified (see
`docs/PHASE-H-REPORT.md`). The browser check of login, roles, lists and sign-out passed.

## Status

Phase I is closed. Final evidence: backend suite 532 passed (exit 0); parity 21 passed (earlier
run, backend export code unchanged since); pattern secret scan over 435 files with no matches;
frontend checks, 17 unit tests, production build and browser check pass.

One item stays open and needs owner approval: the tenant-switch browser check (see
`docs/PHASE-H-REPORT.md`). It is a cutover precondition, not a Phase I deliverable.

## Deviations

Unchanged in Phase I. Each is recorded in `docs/DECISIONS-LOG.md`.
